# 开源组件与来源

## v0.7.0 G3 开发分支

[Blender](https://www.blender.org/) 5.2.0 作为可选独立进程读取受限 OBJ 和二进制 STL，生成仅含几何的预览。[RapidOCR](https://github.com/RapidAI/RapidOCR) 的 rapidocr-onnxruntime 1.4.4 和 [ONNX Runtime](https://github.com/microsoft/onnxruntime) 1.20.1 用于选区识别。仅提交本项目适配代码与合成测试。应用依赖、模型权重和字体分别核准，未将本机预装环境打入安装包。

[Three.js](https://github.com/mrdoob/three.js) 0.187.0（MIT）及同版 GLTFLoader、OrbitControls 由前端按需加载，版本固定在 npm 锁文件。沿用 Konva 10.11.0 的 Transformer 和 Tabulator 6.7.1 的表格组件。[LibreOffice](https://www.libreoffice.org/) 为可选外部程序，用户在本机独立部署，当前仓库不含其程序、字体或安装包。本轮使用 26.2.7.3 验证合成 DOCX 和 PPTX。若改为随包分发，须另行核对所选发行物的许可与通知文件。

## v0.7.0 G2 开发分支

前端直接依赖见 [package.json](static/g2/package.json) 及同目录锁文件。Vue、Element Plus、Konva、Tabulator 用于工作台、框选与表格交互（MIT），PDF.js 及本地 worker 用于文档渲染（Apache-2.0）。Playwright Core 用于测试。Python 版本见 [独立依赖清单](requirements-g2.txt)，包括 FastAPI、Uvicorn、pywebview、python-multipart、cryptography、rfc8785、defusedxml、openpyxl 与 Windows 适配库。系统 Edge/WebView2 由运行环境提供。分发前需按实际构建产物归集许可证、NOTICE 与传递依赖清单。G2 未随 v0.6.3 分发。

## 原版本记录

2026-12-11升级保持以下产品组件固定版本，不增加运行依赖。`static/supply/document_adapter.js`为本项目适配代码；位置/引文/上下文组合参考Hypothesis锚点设计，没有复制其客户端代码。LabelU Image 1.5.2（包声明Apache-2.0）、Docling 2.64.0（代码MIT）、MinerU 2.5.4（包声明AGPL-3.0）的试验环境、模型及第三方分发文件位于独立验证目录，不随产品打包。它们的代码许可不代替模型工件许可核对；实际采用决策和局限见《研集升级技术设计与验收矩阵-20261211》。

Windows 安装版由 PyInstaller 6.16.0 和 Inno Setup 7.1.1 构建；它们是构建工具，不随安装包作为独立开发工具提供。安装包保留此说明、前端组件许可文件及打包的 Python 依赖元数据和许可文件。PyMuPDF 为 AGPL-3.0 / 商业双许可，使用和分发时应遵守适用许可。

核对日期：2026-11-26。以下版本来自本机实际安装元数据及固定下载文件，不声称是各项目的最新版本。业务页面和数据流程为本项目实现，当前未安装或接入完整Label Studio/CVAT服务。

| 组件 | 实际版本 | 用途 | 上游声明 |
|---|---|---|---|
| [Flask](https://github.com/pallets/flask) | 3.1.3 | 本机HTTP服务 | BSD-3-Clause |
| [Werkzeug](https://github.com/pallets/werkzeug) | 3.1.9 | Flask请求/响应与安全下载 | BSD-3-Clause |
| [Konva](https://github.com/konvajs/konva) | 10.11.0 | 交互画布、框选和自由圈画 | MIT |
| [PDF.js](https://github.com/mozilla/pdf.js) | 3.11.174 | 本地连续文档阅览、双页及可选中文本层 | Apache-2.0 |
| [Tabulator](https://github.com/olifolkerd/tabulator) | 6.7.1 | 离线交互表格预览、列排序/筛选与行采用 | MIT |
| [Online3DViewer](https://github.com/kovacsv/Online3DViewer) | 0.18.0 | 浏览器本地 3D 模型预览与当前视角截图 | MIT |
| [Tagify](https://github.com/yairEO/tagify) | 4.39.0 | 文件/区域/批量标签输入、候选选择与标签编辑 | MIT风格文本含额外命名/库销售限制，保留上游完整原文 |
| [Split.js](https://github.com/nathancahill/split) | 1.6.5 | 三栏面板拖动调整宽度 | MIT |
| [Pillow](https://github.com/python-pillow/Pillow) | 13.0.0 | 栅格预览和EXIF方向处理 | MIT-CMU（随包许可与历史声明） |
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) | 1.28.2 | PDF文本和固定页图 | AGPL-3.0 / Artifex商业双许可 |
| [openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) | 3.0.10 | XLSX文本提取 | MIT |
| [python-zstandard](https://github.com/indygreg/python-zstandard) | 0.19.0 | `.blend` 压缩文件分块流式解压解析 | BSD-3-Clause |
| Python标准库 / SQLite | 当前解释器3.11.3配套 | XML、压缩包、哈希、事务存储 | 按Python与SQLite各自声明 |

Office的DOCX/PPTX解析使用Python标准库读取XML和嵌图，没有实际调用python-docx或python-pptx，所以它们不列为运行依赖。Windows.Media.Ocr由本机Windows提供，不属于随项目打包的开源识别模型。

Konva固定文件：`static/vendor/konva.min.js`，下载自 [jsDelivr固定版本](https://cdn.jsdelivr.net/npm/konva@10.11.0/konva.min.js)，对应[上游版本](https://github.com/konvajs/konva/releases/tag/10.11.0)；MIT原文保存在 `static/vendor/Konva-LICENSE.txt`。Python库使用本机安装包，其dist-info中保留各自许可。

V0.2实际接入Tagify JS/CSS与Split.js UMD，固定下载地址分别为 `https://cdn.jsdelivr.net/npm/@yaireo/tagify@4.39.0/dist/tagify.js`、同目录 `tagify.css`、`https://cdn.jsdelivr.net/npm/split.js@1.6.5/dist/split.min.js`，均保存在static/vendor，产品运行不访问CDN。

原文分别保存在 `static/vendor/Tagify-LICENSE.txt`（[v4.39.0上游](https://github.com/yairEO/tagify/blob/v4.39.0/LICENSE)）和 `Split-LICENSE.txt`（[上游](https://github.com/nathancahill/split/blob/master/LICENSE)）。Tagify的额外条款未被删改，组件仍以Tagify原名作为应用依赖使用，不再打包出售为另一套库。标签提交和模态弹窗候选层级由workspace.js通过公开API适配，未修改上游分发文件。

V0.3本地接入 `Online3DViewer 0.18.0`（`static/vendor/o3dv.min.js`，通过 `npm pack online-3d-viewer` 提取固定构建文件），MIT 许可证原文保存在 `static/vendor/Online3DViewer-LICENSE.txt`，运行不访问外部 CDN。

V0.3.1本地接入 `pdfjs-dist 3.11.174`（`static/vendor/pdfjs/{pdf.min.js, pdf.worker.min.js, pdf_viewer.css}`，Apache-2.0 许可证原文保存在 `static/vendor/pdfjs/LICENSE.txt`）与 `tabulator-tables 6.7.1`（`static/vendor/tabulator/{tabulator.min.js, tabulator.min.css}`，MIT 许可证原文保存在 `static/vendor/tabulator/LICENSE.txt`），均通过离线 npm 包提取并固定保存在 `static/vendor/` 下，运行时不访问外部网络。

区域列表、显隐、复制和快捷键的工作流参考[Label Studio官方标注说明](https://labelstud.io/guide/labeling/)，本轮没有复制其编辑器源码或声称已嵌入LSF。保留已有Flask/SQLite与Konva数据链路。

后续打包或对外分发时需随实际使用版本保留版权与许可声明；其中PyMuPDF按其AGPL条款或商业授权安排处理。不能将整个项目描述为“全部组件MIT”。当前没有替用户选定对外分发许可。

开发验证使用pytest 7.3.1、Playwright及本机Microsoft Edge；不参与产品运行。GitHub项目调研另见 `平台文档/前期调研/GitHub项目调研_工艺数据标注.md`。

本轮采用 `Waitress 3.0.2`（Zope Public License 2.1），用于命令行和 Windows 安装版的本机 HTTP 服务。固定依赖见 requirements.txt；安装包随 waitress 发行元数据保留许可证原文。其 Windows 支持及文件响应机制用于解决真实大包在原服务路径出现的间歇性传输错位，不改变业务接口、数据契约或监听地址。

2026-11-28业务规则与交付优化参考了[Label Studio数据模型](https://github.com/HumanSignal/label-studio/blob/develop/label_studio/tasks/models.py)中候选与人工标注分离、[CVAT备份边界](https://docs.cvat.ai/docs/dataset_management/backup/)及[Frictionless资源描述](https://datapackage.org/standard/data-resource/)中的路径、字节数、哈希思想。本轮未复制这些项目源码、未捆绑其服务或新增运行依赖；研集交付契约为自身扩展，不宣称已获得Frictionless完整规范认证。
