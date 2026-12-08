# 致谢与第三方组件

## 上游项目

- **内核改编自 [unmev/douyin-auto-fire](https://github.com/unmev/douyin-auto-fire)**
  （PolyForm Noncommercial 1.0.0）。本项目保留其许可与署名要求，改进点见 `README.md`。
- **仿生点击与风控雷达参考 [xuezhangjam/DouyinSparkAssistant](https://github.com/xuezhangjam/DouyinSparkAssistant)**
  （MIT）：坐标微调、分段鼠标移动、元素内随机取点、关闭 `AutomationControlled` 特征，
  以及「页面出现风控文案即中止并引导人工验证」的雷达思路。

## 运行时第三方组件（不随本仓库分发）

手机版 APK 会把这些组件打进安装包；自行构建时请从各自上游获取并遵守其许可：

| 组件 | 用途 | 许可（以上游为准） |
| --- | --- | --- |
| proot | 在 Android 上运行 Debian rootfs | GPL-2.0 |
| talloc（`libtalloc.so.2`） | proot 依赖 | LGPL-3.0 |
| libatomic（`libatomic.so.1`） | 旧版 Android 缺失的原子操作库 | GPL-3.0 + GCC 运行时库例外 |
| libandroid-shmem / loader / loader32 | Termux 相关运行库与加载器 | GPL-3.0 |
| Debian rootfs、Python、Playwright、Chromium | 运行环境与浏览器自动化 | 各自许可（BSD / Apache-2.0 等） |
| FastAPI、uvicorn、SQLite | 面板服务端 | MIT / BSD |

## 本仓库内容

除上述第三方部分外，本仓库源码按 `LICENSE`（PolyForm Noncommercial 1.0.0）发布，
仅供个人学习与非商业用途使用。
