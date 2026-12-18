"""Local T12 observation workbook. Completeness review only, never a release decision."""
from __future__ import annotations

import argparse
import hashlib
import re
from datetime import date, datetime
from pathlib import Path
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

LOTS = ("冰箱", "洗衣机", "空调", "厨电", "小家电", "CMF", "用户反馈")
CASES = ("完整预备", "自由讲解", "工艺表批核", "多人独立", "企业补件", "部分交付", "增量交接", "受限现场")
FORMS = ("图像", "文档", "表格", "模型", "修订对照")
HEADERS = {
    "资料": "类别 批次代号 来源 版本 授权索引 脱敏复核 用途 允许位置 保留至 资料负责人 方案定位 决策依据 无讲解核收 补件或修订 重复回件 图像 文档 表格 模型 修订对照",
    "现场": "类别 场景 适用 排除理由 构建 环境 实样结果 实样证据 范围对账 试用结果 岗位 参与代号 第二人 隔离证明 首存秒 交接或现场核验秒 中断秒 求助次数 求助与介入 返工与恢复 额外动作数 重复录入数 上下文丢失数 收件复述封存 对照结果 观察索引 企业签认 缺陷号 复测索引",
}
STATES = ("未执行", "阻塞", "失败", "通过")


def template(path):
    book = Workbook()
    book.remove(book.active)
    for name, columns in HEADERS.items():
        sheet = book.create_sheet(name)
        sheet.append(columns.split())
        for lot in LOTS:
            if name == "资料":
                sheet.append([lot])
            else:
                for case in CASES:
                    sheet.append([lot, case, None, None, None, None, STATES[0], None, None, STATES[0]])
        sheet.freeze_panes = "B2" if name == "资料" else "C2"
        sheet.auto_filter.ref = sheet.dimensions
        sheet.row_dimensions[1].height = 28
        for cell in sheet[1]:
            cell.font = Font(color="FFFFFF", bold=True)
            cell.fill = PatternFill("solid", fgColor="145760")
            col = cell.column_letter
            sheet.column_dimensions[col].width = max(16, 2*len(cell.value)+6)
            choices = {
                "来源": ("授权实样", "来源待辨", "演练"),
                "适用": ("是", "否"), "实样结果": STATES, "试用结果": STATES,
                "对照结果": ("正确", "遗漏", "误解", "不可见"),
            }.get(cell.value)
            if choices:
                rule = DataValidation(type="list", formula1='"' + ",".join(choices) + '"',
                                      showErrorMessage=True, allow_blank=True)
                sheet.add_data_validation(rule)
                rule.add(f"{col}2:{col}{sheet.max_row}")
    with path.open("xb") as dest:
        book.save(dest)


def rows(sheet, columns, expected):
    if sheet.max_column != len(columns) or sheet.max_row != expected+1:
        raise ValueError("表格行列不符")
    data = sheet.iter_rows()
    if [c.value for c in next(data)] != columns:
        raise ValueError("列名不符")
    for cells in data:
        if any(c.data_type in ("f", "e", "b") for c in cells):
            raise ValueError("请使用原始值，禁止公式、错误值和布尔值")
        yield dict(zip(columns, (str(c.value).strip() if c.value is not None else "" for c in cells)))


def filled(row, names):
    excluded = {"", "-", "无", "待定", "不适用", "否", "未授权", "未通过", "未执行", "失败",
                "未签认", "待补", "n/a", "阻塞", "待核", "未核实", "未覆盖", "未知"}
    return all(row[k].casefold() not in excluded for k in names.split())


def inspect_book(path, build, today=None):
    if not re.fullmatch("[a-f0-9]{40}", build):
        raise ValueError("需要完整 Git 提交号")
    with ZipFile(path) as archive:
        if len(archive.infolist()) > 128 or sum(i.file_size for i in archive.infolist()) > 4 << 20:
            raise ValueError("工作簿超限")
    book = load_workbook(path, keep_links=False)
    try:
        if set(book.sheetnames) != set(HEADERS):
            raise ValueError("工作表不符")
        lots, cases = (list(rows(book[n], h.split(), size))
                       for (n, h), size in zip(HEADERS.items(), (7, 56)))
    finally:
        book.close()
    if ({r["类别"] for r in lots} != set(LOTS) or
            {(r["类别"], r["场景"]) for r in cases} != {(l, c) for l in LOTS for c in CASES}):
        raise ValueError("重复或缺少固定样本与场景")
    gaps = []
    valid, forms, used = set(), set(), set()
    for r in lots:
        lot = r["类别"]
        extra = "方案定位 决策依据" if lot in LOTS[:5] else "无讲解核收 补件或修订 重复回件"
        try:
            end = datetime.fromisoformat(r["保留至"]).date()
        except ValueError:
            end = date.min
        batch = r["批次代号"].casefold()
        covered = {k for k in FORMS if filled(r, k)}
        if (not filled(r, "批次代号 版本 授权索引 脱敏复核 用途 允许位置 资料负责人 "+extra)
                or end < (today or date.today()) or r["来源"] != "授权实样"
                or not covered or batch in used or (lot == "CMF" and "表格" not in covered)):
            gaps.append(lot+" 资料、授权或独立批次证据不足")
            continue
        used.add(batch)
        valid.add(lot)
        forms.update(covered)
    gaps.extend(k+" 缺覆盖" for k in FORMS if k not in forms)
    applied, scenarios = set(), set()
    for r in cases:
        lot, case = r["类别"], r["场景"]
        key = lot+" "+case
        if r["适用"] == "否":
            if not filled(r, "排除理由") or any(r[k] != "未执行" for k in ("实样结果", "试用结果")):
                gaps.append(key+" 排除依据缺失或与结果冲突")
            continue
        if r["适用"] != "是":
            gaps.append(key+" 适用性未核对")
            continue
        applied.add(lot)
        scenarios.add(case)
        if (lot not in valid or r["构建"] != build or r["实样结果"] != "通过"
                or not filled(r, "环境 实样证据 范围对账")):
            gaps.append(key+" 实样或构建待核")
        if (r["试用结果"] != "通过" or r["对照结果"] != "正确"
                or not filled(r, "岗位 参与代号 收件复述封存 观察索引 企业签认")
                or (r["缺陷号"] and not filled(r, "复测索引"))):
            gaps.append(key+" 现场、签认或复测待核")
        if case == "多人独立" and (not filled(r, "第二人 隔离证明")
                                or r["第二人"].casefold() == r["参与代号"].casefold()):
            gaps.append(key+" 缺独立双人证据")
        measures = "首存秒 交接或现场核验秒 中断秒 求助次数 额外动作数 重复录入数 上下文丢失数".split()
        if not all(re.fullmatch(r"[0-9]{1,9}", r[k]) for k in measures):
            gaps.append(key+" 缺非负整数观测值")
        elif (int(r[measures[0]]) > int(r[measures[1]]) or int(r[measures[2]]) > int(r[measures[1]])
              or (int(r["求助次数"]) and not filled(r, "求助与介入"))
              or (any(int(r[k]) for k in ("中断秒", "重复录入数", "上下文丢失数")) and not filled(r, "返工与恢复"))):
            gaps.append(key+" 计时或介入记录待核")
    gaps.extend(k+" 缺适用场景" for k in LOTS if k not in applied)
    gaps.extend(k+" 未覆盖" for k in CASES if k not in scenarios)
    return gaps


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "check"])
    parser.add_argument("path", type=Path)
    parser.add_argument("--build")
    args = parser.parse_args()
    if args.action == "init":
        template(args.path)
    else:
        if not args.build:
            parser.error("check 需要 --build")
        digest = hashlib.sha256(args.path.read_bytes()).hexdigest()
        issues = inspect_book(args.path, args.build)
        if digest != hashlib.sha256(args.path.read_bytes()).hexdigest():
            raise SystemExit("检查期间文件发生变化")
        print("本地工作簿 SHA256", digest)
        print(*issues, sep="\n")
        print("待补项", len(issues), "仅核对字段，授权、签认真实性及验收结论须人工复核")
        raise SystemExit(2 if issues else 0)
