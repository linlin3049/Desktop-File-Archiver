# 桌面文件归档助手 v1.0.0（Desktop-File-Archiver）

自动归档桌面文件的 Windows 小工具：把文件拖进悬浮小窗，或让指定文件夹定时自动归类，文件会按规则进入对应分类文件夹；放错了可一键撤销。单个 exe，双击即用。

- 版本：**v1.0.0**
- 作者：**林霖**
- QQ 交流群：**1105823750** · GitHub：https://github.com/linlin3049/Desktop-File-Archiver

---

## 核心功能

- **自动归档桌面文件**：拖拽归档 + 定时扫描自动归类，支持归档前预览与改目标。
- **自动学规则**：接管已有分类目录即可生成分类规则，手动规则优先，白名单放行。
- **一键撤销**：误归档整批退回原位置。
- **5 套主题换肤**、悬浮球收起、开机自启。

---

## 界面预览

设置主界面（项目、主题、悬浮窗与自动归类等）：

![设置主界面](assets/screenshots/main.png)

两个项目的拖拽归档小窗（支持双项目并行、预览改目标、撤销回退）：

![拖拽归档小窗](assets/screenshots/drop_windows.png)

---

## 下载与运行

1. 下载成品：[Desktop-File-Archiver_v1.0.0.zip](https://github.com/linlin3049/Desktop-File-Archiver/releases/download/v1.0.0/Desktop-File-Archiver_v1.0.0.zip)（约 15 MB，Windows 10/11 64 位），解压后双击 exe 运行，无需安装 Python。源码 zip 见 [Releases](https://github.com/linlin3049/Desktop-File-Archiver/releases/latest) 页面底部或仓库右上角「Code → Download ZIP」。
2. 首次使用：在设置页「归档项目」点「＋ 新增项目」，填名称并选归档根目录。
3. 在「主题设置」开启「显示此窗口」呼出悬浮小窗；需要定时归档时在「自动归类」添加任务。

---

## 从源码运行

需要 Windows + Python 3.13（带 tkinter）：

```bash
pip install pillow pypdf tkinterdnd2
python main.py
```

依赖见 `requirements.txt`。

## 重新打包 exe

```bash
pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --name "桌面文件归档助手" ^
  --icon "build/app.ico" ^
  --add-data "assets/skins/header_bands;assets/skins/header_bands" ^
  --add-data "assets/app.ico;assets" ^
  --hidden-import=pypdf --hidden-import=tkinterdnd2 --hidden-import=PIL ^
  --exclude-module=numpy --exclude-module=lxml --exclude-module=openpyxl ^
  --exclude-module=pptx --exclude-module=matplotlib --exclude-module=pandas --exclude-module=scipy ^
  --exclude-module=tkcalendar --exclude-module=docx ^
  --exclude-module=PIL._avif --exclude-module=PIL.AvifImagePlugin ^
  --exclude-module=PIL._webp --exclude-module=PIL.WebPImagePlugin ^
  --exclude-module=PIL._imagingcms --exclude-module=PIL._imagingmath ^
  --exclude-module=ssl --exclude-module=_ssl --exclude-module=urllib --exclude-module=http ^
  --exclude-module=email --exclude-module=asyncio --exclude-module=multiprocessing ^
  --exclude-module=concurrent --exclude-module=ftplib --exclude-module=xmlrpc ^
  --distpath "./dist" --workpath "./build/pyinstaller" --specpath "./build" main.py
```

注意不要排除 `PIL._imagingtk`、`hashlib`、`fnmatch`，否则悬浮球透明图或 PDF 抽取会失效。

---

## 目录结构

```text
Desktop-File-Archiver/
├── main.py                  # 入口与主窗口
├── app/                     # 配置、数据库、规则、归类、预览、悬浮窗、设置页、主题
├── assets/
│   ├── app.ico              # 应用图标
│   └── skins/header_bands/  # 5 张顶栏横幅
├── build/app.ico            # 打包用图标
├── requirements.txt
└── README.md
```

成品 exe 不放在源码里，请从 [Releases](https://github.com/linlin3049/Desktop-File-Archiver/releases/latest) 下载 zip。
