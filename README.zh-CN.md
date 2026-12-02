# Figurine Studio 中文快速开始

把静止实物的视频或多角度照片做成高斯模型，交付二进制 PLY 和直接从模型渲染的预览。可以保留整个环境，也可以通过前景遮罩单独重建手办。AI 补全是按需选择的展示版本。

## 从零安装

1. 准备 Git、Python 3.10 以上及 venv/pip、能在终端运行的 FFmpeg 和 ffprobe。训练需要 Vulkan 硬件 GPU 与对应驱动。后台预览还需要 CMake 3.16 以上和 C++17 编译器。Windows 可用带桌面 C++ 工作负载和 Windows SDK 的 Visual Studio Build Tools。
2. 把仓库克隆到 Codex 的用户技能目录。默认路径是 `~/.codex/skills/figurine-studio`。若设置了 CODEX_HOME，使用其下的 skills 子目录。以下示例使用 Windows PowerShell；Linux/macOS 的命令见[英文指南](README.md)。

~~~powershell
$skills = if ($env:CODEX_HOME) { Join-Path $env:CODEX_HOME 'skills' } else { Join-Path $HOME '.codex/skills' }
git clone https://github.com/952JO/figurine-studio.git (Join-Path $skills 'figurine-studio')
Set-Location (Join-Path $skills 'figurine-studio')
~~~

3. 选择数据盘。把示例中的 D:/Scans 换成实际路径。剩余空间阈值也可调整。以下命令下载官方固定版本的 Vulkan 引擎并校验散列，在项目盘创建独立 Python 环境，从源码编译后台预览工具。

~~~powershell
python setup_studio.py --root "D:/Scans" --reserve-gib 20 --fetch-engine --install-python --build-renderer
python run.py studio doctor
~~~

自动获取引擎支持 Windows x64、Ubuntu x64。如果已有相容的 Vulkan CLI，把 `--fetch-engine` 换成 `--spirula "实际的可执行文件路径"`。Apple Silicon 用户使用上游 macOS arm64 发行包并提供 CLI 实际路径。若有多张可用显卡，按 doctor 输出运行 `python setup_studio.py --device "完整设备名称"`。单张可用硬件 GPU 自动选择。配置写入本地忽略文件，无需更改全局环境变量。

4. 新开 Codex 对话，提供素材并说 **“用 $figurine-studio 把这个手办建成独立模型，给我 PLY 和旋转视频。”** 有明确实物素材时也可以直接说“做高斯泼溅”。

## 怎样验收

- 先看抽样图和相机注册情况。能处理不完整的拍摄弧段，未拍到的部位要单独说明。
- 独立物体需要与每张图对齐的前景遮罩。可提供现成遮罩，或让 Codex 标注关键帧、插值后逐段修正。全场景训练可以直接使用原图。
- 训练完成后查看该次 run.json 的设备、Vulkan 后端和步数。让 Codex 从最终 PLY 增加不同于手机路线的机位。只有照片或训练图对比不能证明模型已正确导出。
- 要求“AI 补背面”时会保留实拍版，并将推测区域写进新模型的来源记录。外传个人素材前须取得具体授权。
- 本仓库的实机 GPU 端到端验证在 Windows x64 完成。其他系统的通用脚本、编译器和渲染测试与实际 GPU 训练兼容性分别判断。没有实物尺寸时，模型不具备绝对尺寸标定。

[完整命令](references/workflow.md) · [AI 补全操作](references/completion.md) · [Spirula 官方发行包](https://github.com/harry7557558/spirula-studio/releases/tag/v2026.11.27)
