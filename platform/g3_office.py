"""Isolated Windows LibreOffice conversion of restricted, passive OOXML files."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.parse import unquote
from zipfile import ZipFile

from defusedxml import ElementTree as ET

from g2_domain import Problem, require
from g2_exchange import ExchangeError, _archive, _zip_prefix

MAX_INPUT = 32 << 20
MAX_EXPANDED = 96 << 20
MAX_OUTPUT = 80 << 20
TIMEOUT = 60
_LOCK = threading.Lock()
_TYPES = {
    ".docx": ("word/document.xml", "wordprocessingml.document"),
    ".pptx": ("ppt/presentation.xml", "presentationml.presentation"),
}
_PROFILE = """<oor:items xmlns:oor="http://openoffice.org/2001/registry">
<item oor:path="/org.openoffice.Office.Common/Security/Scripting">
<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>
<prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop></item>
<item oor:path="/org.openoffice.Office.Jobs/Jobs/org.openoffice.Office.Jobs:Job['UpdateCheck']/Arguments">
<prop oor:name="AutoCheckEnabled" oor:op="fuse"><value>false</value></prop></item>
</oor:items>"""


def executable() -> Path:
    override = os.environ.get("YANJI_SOFFICE")
    paths = [Path(override)] if override else [
        Path(os.environ[key]) / "LibreOffice/program/soffice.exe"
        for key in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)") if key in os.environ
    ]
    for path in paths:
        if (os.name == "nt" and path.is_absolute() and not str(path).startswith("\\\\")
                and path.name.lower() == "soffice.exe" and path.is_file()):
            return path.resolve(strict=True)
    raise Problem("UNSUPPORTED", "未配置本机 LibreOffice，请提供同版 PDF")


def _invalid(ok):
    require(ok, "INVALID", "仅支持无宏、无外链且无嵌入程序的 DOCX 或 PPTX，请提供同版 PDF")


def _limit(ok):
    require(ok, "LIMIT", "文档超过预览资源上限，请提供同版 PDF")


def _validate(path, ext):
    part, kind = _TYPES[ext]
    with path.open("rb") as stream:
        _zip_prefix(stream)
        with ZipFile(stream) as archive:
            _archive(archive)
            names = set(archive.namelist())
            _limit(len(names) <= 2048 and sum(i.file_size for i in archive.infolist()) <= MAX_EXPANDED)
            _invalid({part, "[Content_Types].xml", "_rels/.rels"} <= names)
            content_type = main_rel = False
            nodes = 0
            for info in archive.infolist():
                name = info.filename
                lower = name.lower()
                _invalid(not any(x in lower for x in ("vba", "activex", "/embeddings/", "externallinks")))
                if not lower.endswith((".xml", ".rels")):
                    _invalid(lower.endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp")))
                    with archive.open(info) as f:
                        _invalid(f.read(2) != b"PK")
                        while f.read(65536):
                            pass
                    continue
                _limit(info.file_size <= 12 << 20)
                with archive.open(info) as f:
                    depth = 0
                    for event, elem in ET.iterparse(f, events=("start", "end"), forbid_dtd=True):
                        if event == "end":
                            depth -= 1
                            elem.clear()
                            continue
                        nodes += 1
                        depth += 1
                        _limit(depth <= 64 and nodes <= 600000)
                        tag = elem.tag.split("}")[-1].lower()
                        _invalid(tag not in {"altchunk", "oleobject", "control", "instrtext",
                                             "fldsimple", "hyperlink", "hlinkclick", "hlinkhover",
                                             "attachedtemplate", "object", "subdoc"})
                        for key, value in elem.attrib.items():
                            if key.split("}")[-1].lower() in {"href", "src", "action", "link"}:
                                _invalid(False)
                            if "contenttype" in key.lower():
                                _invalid("macroenabled" not in value.lower())
                        if name == "[Content_Types].xml" and elem.get("PartName") == "/" + part:
                            _invalid(not content_type)
                            content_type = elem.get("ContentType") == (
                                "application/vnd.openxmlformats-officedocument." + kind + ".main+xml")
                            _invalid(content_type)
                        if tag == "relationship":
                            rel = elem.attrib["Type"].rsplit("/", 1)[-1].lower()
                            target = unquote(elem.attrib["Target"])
                            _invalid(elem.get("TargetMode", "Internal") == "Internal"
                                     and not target.startswith(("//", "\\"))
                                     and not re.search(r"[:\\?#%\x00-\x1f]", target)
                                     and rel not in {"hyperlink", "externallink", "oleobject",
                                                     "attachedtemplate", "package", "vbaproject"})
                            if name == "_rels/.rels" and rel == "officedocument":
                                _invalid(not main_rel and target.lstrip("/") == part)
                                main_rel = True
            _invalid(main_rel and content_type)


def _convert(exe, work, source, profile):
    import win32con
    import win32event
    import win32job
    import win32process
    args = [str(exe), "-env:UserInstallation=" + profile.as_uri(), "--headless",
            "--norestore", "--nodefault", "--nofirststartwizard", "--convert-to", "pdf",
            "--outdir", str(work), str(source)]
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA",
        "USERPROFILE", "APPDATA", "LOCALAPPDATA", "SYSTEMDRIVE", "COMSPEC"}}
    env.update(TEMP=str(work), TMP=str(work), PATH=str(exe.parent) + ";" +
               str(Path(env["SYSTEMROOT"]) / "System32"), SAL_DISABLE_OPENCL="1")
    job = win32job.CreateJobObject(None, "YanjiOffice-" + os.urandom(16).hex())
    try:
        cls = win32job.JobObjectExtendedLimitInformation
        limits = win32job.QueryInformationJobObject(job, cls)
        limits["BasicLimitInformation"].update(
            LimitFlags=win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE |
                       win32job.JOB_OBJECT_LIMIT_JOB_MEMORY | win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS,
            ActiveProcessLimit=6)
        limits["JobMemoryLimit"] = 1024 << 20
        win32job.SetInformationJobObject(job, cls, limits)
        proc, thread, _, _ = win32process.CreateProcess(
            str(exe), subprocess.list2cmdline(args), None, None, False,
            win32con.CREATE_SUSPENDED | win32con.CREATE_NO_WINDOW | win32con.CREATE_UNICODE_ENVIRONMENT,
            env, str(work), win32process.STARTUPINFO())
        try:
            try:
                win32job.AssignProcessToJobObject(job, proc)
            except BaseException:
                win32process.TerminateProcess(proc, 1)
                raise
            win32process.ResumeThread(thread)
            if win32event.WaitForSingleObject(proc, TIMEOUT * 1000) != win32event.WAIT_OBJECT_0:
                win32job.TerminateJobObject(job, 1)
                raise Problem("LIMIT", "Office 转换超时，请提供同版 PDF")
            _invalid(win32process.GetExitCodeProcess(proc) == 0)
        finally:
            thread.Close()
            proc.Close()
    finally:
        job.Close()


def _prepare(source_path, ext, folder):
    exe = executable()
    source = folder / ("source" + ext)
    with source_path.open("rb") as src, source.open("xb") as dest:
        _limit(os.fstat(src.fileno()).st_size <= MAX_INPUT)
        shutil.copyfileobj(src, dest, 65536)
    _validate(source, ext)
    profile = folder / "profile"
    (profile / "user").mkdir(parents=True)
    (profile / "user/registrymodifications.xcu").write_text(_PROFILE, encoding="utf8")
    if not _LOCK.acquire(timeout=2):
        raise Problem("BUSY", "其他文档正在转换，请稍后再试")
    try:
        _convert(exe, folder, source, profile)
    finally:
        _LOCK.release()
    pdf = folder / "source.pdf"
    _invalid(pdf.is_file() and not pdf.is_symlink())
    _limit(pdf.stat().st_size <= MAX_OUTPUT)
    with pdf.open("rb") as src:
        _invalid(src.read(5) == b"%PDF-")
        src.seek(-min(1024, pdf.stat().st_size), 2)
        _invalid(src.read().rstrip().endswith(b"%%EOF"))
    _normalize(pdf)
    return pdf


def _normalize(pdf):
    """Normalize only fixed-width metadata of freshly exported, unsigned PDFs."""
    data = bytearray(pdf.read_bytes())
    begin = data.rfind(b"<x:xmpmeta")
    end = data.rfind(b"</x:xmpmeta>")
    if 0 < begin < end:
        for tag in (b"CreateDate", b"ModifyDate", b"MetadataDate"):
            pattern = rb"(?<=<xmp:" + tag + rb">)\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?=[+Z-])"
            data[begin:end] = re.sub(pattern, b"2000-01-01T00:00:00", data[begin:end])
    # Restrict changes to the Info dictionary and final trailer.
    info = data.rfind(b"<</Creator<")
    if info > 0:
        data[info:] = re.sub(rb"(?<=/CreationDate\(D:)\d{14}", b"20000101000000", data[info:], count=1)
    trailer = data.rfind(b"trailer")
    if trailer > 0:
        # Vendor checksum no longer describes the normalized export. Omit the
        # optional key while preserving all offsets used by the xref table.
        data[trailer:] = re.sub(rb"/DocChecksum /[0-9a-fA-F]{32}\b",
                                lambda match: b" " * len(match[0]), data[trailer:], count=1)
        ids = re.search(rb"/ID\s*\[\s*<([0-9A-Fa-f]{32})>\s*<([0-9A-Fa-f]{32})>\s*\]", data[trailer:])
        if ids:
            stable = hashlib.sha256(memoryview(data)[:trailer]).hexdigest()[:32].upper().encode()
            for index in (1, 2):
                data[trailer+ids.start(index):trailer+ids.end(index)] = stable
    pdf.write_bytes(data)


@contextmanager
def preview(source_path: Path, label: str, temp_root: Path):
    """The returned path is owned by this context and expires on exit."""
    ext = Path(label).suffix.lower()
    require(ext in _TYPES, "UNSUPPORTED", "仅支持 DOCX 或 PPTX 预览")
    try:
        root = str(Path(temp_root).resolve())
        if os.name == "nt" and not root.startswith("\\\\"):
            root = "\\\\?\\" + root
        scope = tempfile.TemporaryDirectory(prefix="office-", dir=root)
    except OSError as exc:
        raise Problem("STORAGE", "预览临时目录不可用") from exc
    try:
        directory = scope.name.removeprefix("\\\\?\\")
        try:
            pdf = _prepare(Path(source_path), ext, Path(directory).resolve())
        except Problem:
            raise
        except ExchangeError as exc:
            raise Problem(exc.code, "文档容器校验失败") from exc
        except Exception as exc:
            raise Problem("INVALID", "Office 预览失败，请提供同版 PDF") from exc
        yield pdf
    finally:
        for attempt in range(10):
            try:
                scope.cleanup()
                break
            except OSError:
                if attempt == 9:
                    raise Problem("STORAGE", "临时预览文件清理失败")
                time.sleep(.2)
