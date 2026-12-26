# 北风号 · 星际邮差 07

一名提着青光信标、背着蜡封信件的三头身邮差。帽徽上的飞翼信封、披风上的轨道星和邮包搭扣都可以单独编辑。打开 [gt_chibi_courier.blend](gt_chibi_courier.blend) 即可从正面中立姿势开始。

![邮差正面、右侧、背面、左侧、顶面与底面正交检视图](previews/six_view_audit.png)

| 工程信息 | R04 |
| --- | --- |
| 运行环境 | Blender 4.5.18 LTS，米制，24 fps，第 1–80 帧 |
| 角色 | 258 个对象，25 种在用节点材质，25 条可编辑发束曲线 |
| 骨架与表情 | `Courier` 有 48 根骨骼、4 条双骨 IK 链。`Head` 有 6 个表情键，另有 Basis |
| 动画 | `Chibi_Jog` 和 `Salute_Wave` 两个 Action，分别放在同名 NLA 轨道 |
| 依赖 | 无外链库、外部图像、付费插件、几何节点或模拟缓存。造型与着色数据均在工程内 |
| 文件指纹 | SHA-256 `3149caed424023eb0593a688739bf7d1c61ea82e927e16120dd64efd57287bd9` |

## 从哪里开始

1. 打开工程，保留禁用自动执行脚本的设置。第 1 帧为中立姿势。切到材质预览查看虹膜渐变、布料纹理和灯芯。打开视图叠加层可见骨架，必要时选择 `Courier` 并开启骨架的“在前面”显示。
2. 在时间轴播放第 2–26 帧看原地小跑，第 26 帧与第 2 帧重合。连续循环用第 2–25 帧。第 32–80 帧为角色左手敬礼挥手，右手持灯。用 NLA 编辑器进入相应片段修改关键帧。
3. 在第 1 帧选择 `Head`，在网格数据的形态键面板将单个表情值从 0 调到 1。眉、眼、腮红和嘴部由原生驱动器联动。试下一个表情前先归零。
4. 进入 `Courier` 的姿态模式，在 `Forearm.L/R` 或 `Shin.L/R` 的 IK 约束中调节影响值。0 使用 FK，1 使用 IK。移动对应的 `IK_Arm`、`IK_Leg` 目标，用同侧 `Pole_Arm`、`Pole_Leg` 调整弯曲方向。两种控制器均带有左右后缀。编辑已有动作时先在副本上操作。

## 分件索引

| 顶层集合 | 对象数 | 可编辑内容 |
| --- | ---: | --- |
| `01_Chibi_Body_Face` | 59 | 分件四边面素体、表情层、骨架。素体为 23 个独立闭合壳体 |
| `02_Stylized_Hair` | 26 | 后发体块、卷发、刘海、鬓角及双股呆毛。编辑曲线控制点和半径可改发型 |
| `03_Outfit_Boots` | 122 | 分别开关 `Station cap`、`Hoodie`、`Dungarees`、`Flight cape`、`Moon boots` |
| `04_Courier_Props` | 51 | `Satchel`、`Crossbody sling`、`Letters`、`Beacon`。选 `Luminous core`，把 Principled BSDF 的发光强度从 3 调到 0 可熄灯 |

## 检视图与动画预览

六张 512 × 512 透明 PNG 与 1536 × 1024 拼图对应第 1 帧，使用 Cycles CPU、4 采样与 CPU 降噪。相机矩阵、边距和哈希见 [views.json](previews/views.json)。侧视图可观察左手与包体间隙。关闭 `Station cap` 集合可检查两股呆毛与顶发的连接。

[正面](previews/front.png) · [右侧](previews/right.png) · [背面](previews/back.png) · [左侧](previews/left.png) · [顶面](previews/top.png) · [底面](previews/bottom.png)

工程只保存角色及其控制结构。预览脚本临时布置灯光和相机，退出时不保存场景。正式动画预览与实测探针记录已就位：[courier_motion.mp4](previews/courier_motion.mp4)（1920 × 1080、24 fps、144 帧、6.000 秒、单路无声 H.264 `yuv420p`、`+faststart`、`moov` 位于 `mdat` 之前，SHA-256 `f759c9b12d20660dd3245a8183931d310246f6d6242c25bed16ce74b70ec9305`）与 [courier_motion.ffprobe.json](previews/courier_motion.ffprobe.json)（编排 3 次小跑和 1 次敬礼）。

## 复验与复现

在项目根目录运行，命令中的 `blender` 指 Blender 4.5.18 LTS。首条命令为默认严格全量验收（覆盖完整性、可编辑性、复杂度、姿态与双侧表情、脱帽呆毛、手包间隙、MP4 容器与探针核心规格/共有字段及双哈希跨版本比对、21 文件隐私审计），需要 PATH 中的 `ffprobe`；第二条仅试跑视频编排与取景。

```sh
blender -b --factory-startup --disable-autoexec gt_chibi_courier.blend --python-exit-code 1 --python scripts/verify_gt_chibi.py
blender -b --factory-startup --disable-autoexec gt_chibi_courier.blend --python-exit-code 1 --python scripts/render_mp4.py -- --dry-run
```

（若在开发期尚未生成视频时仅核对静态预览，可附加 `-- --allow-pending-mp4`，该选项仅允许视频与探针同时缺席。）

复建和检视请使用新路径。六视图默认写入 `work/preview_r04/six`，可用 `--out` 指定其他空目录。下列检视命令读取根目录工程。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/build_gt_chibi.py -- --out work/rebuild/gt_chibi_courier.blend
blender -b --factory-startup --disable-autoexec gt_chibi_courier.blend --python-exit-code 1 --python scripts/render_6views.py -- --out work/proof
blender -b --factory-startup --disable-autoexec gt_chibi_courier.blend --python-exit-code 1 --python scripts/render_6views.py -- --hat-off --out work/hat-proof
```

**正式制作与验收**　确保渲染资源可用，PATH 同时包含 `ffmpeg` 和 `ffprobe`。`previews/` 应只含与工程对应的七张 PNG 和 `views.json`。第一条命令使用 `ffmpeg` 无重编码重封装、清理元数据并启用 `+faststart`，经实际解码计帧、容器及隐私检查后，整目录切换至包含 `courier_motion.mp4` 和 `courier_motion.ffprobe.json` 的版本。保留旧静态目录，失败时保留暂存材料。第二条命令为默认严格验收，跨版本核验 MP4 核心规格、所有探针共有字段以及工程与视频 SHA-256。

```sh
blender -b --factory-startup --disable-autoexec gt_chibi_courier.blend --python-exit-code 1 --python scripts/render_mp4.py -- --render
blender -b --factory-startup --disable-autoexec gt_chibi_courier.blend --python-exit-code 1 --python scripts/verify_gt_chibi.py
```

原件哈希只标识当前文件。另存或重建后应比较场景内容并重新生成配套预览清单。评测修改后的副本时可按题目指定检查项单独运行。

[四道评测题及量化标准](GT_SPEC_AND_TASKS.md) · [来源与授权范围](LICENSE_AND_PROVENANCE.md) · [设计与复建记录](UNIQUENESS_MANIFEST.md)
