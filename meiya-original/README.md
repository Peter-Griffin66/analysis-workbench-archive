# 美亚分析大师 FS-6600

本目录对应原厂试用版 **3.1.03011**。随包的安装批处理、软件指南和校验清单可在这里查看。完整安装介质存放在本仓库的[美亚安装包发布页](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/tag/meiya-fs6600-3.1.03011)。

[原版主程序 AnalyzeMaster.exe](bin/AnalyzeMaster.exe) 取自本机对应版本的安装目录。运行该程序需要配套组件，完整安装请使用下方分卷。

已登录 GitHub CLI 的用户可在本目录用一条命令下载所有分卷，然后运行还原脚本。

```powershell
gh release download meiya-fs6600-3.1.03011 --repo Peter-Griffin66/analysis-workbench-archive --pattern "setup_trial_FS-6600_3.1.03011.zip.*"
.\restore.ps1
```

通过浏览器下载的步骤如下。

1. 下载发布页中后缀为 `.001` 到 `.035` 的全部 35 个分卷。
2. 将本目录中的 `restore.ps1` 和 `parts.json` 与全部分卷放在同一目录。在 PowerShell 中运行 `.\restore.ps1`。它按顺序合并，并验证各分卷和完整 ZIP 的 SHA-256。
3. 解压生成的 `setup_trial_FS-6600_3.1.03011.zip`，按随包软件指南安装。

完整文件为 2,304,525,855 字节，SHA-256 为 `b2181ca6731d9b7c32d71ac061ce1f80a93078e5db5d6bab7e1c00aa3c0ac115`。

<details><summary>各分卷下载</summary>

- [setup_trial_FS-6600_3.1.03011.zip.001](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.001)
- [setup_trial_FS-6600_3.1.03011.zip.002](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.002)
- [setup_trial_FS-6600_3.1.03011.zip.003](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.003)
- [setup_trial_FS-6600_3.1.03011.zip.004](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.004)
- [setup_trial_FS-6600_3.1.03011.zip.005](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.005)
- [setup_trial_FS-6600_3.1.03011.zip.006](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.006)
- [setup_trial_FS-6600_3.1.03011.zip.007](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.007)
- [setup_trial_FS-6600_3.1.03011.zip.008](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.008)
- [setup_trial_FS-6600_3.1.03011.zip.009](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.009)
- [setup_trial_FS-6600_3.1.03011.zip.010](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.010)
- [setup_trial_FS-6600_3.1.03011.zip.011](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.011)
- [setup_trial_FS-6600_3.1.03011.zip.012](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.012)
- [setup_trial_FS-6600_3.1.03011.zip.013](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.013)
- [setup_trial_FS-6600_3.1.03011.zip.014](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.014)
- [setup_trial_FS-6600_3.1.03011.zip.015](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.015)
- [setup_trial_FS-6600_3.1.03011.zip.016](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.016)
- [setup_trial_FS-6600_3.1.03011.zip.017](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.017)
- [setup_trial_FS-6600_3.1.03011.zip.018](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.018)
- [setup_trial_FS-6600_3.1.03011.zip.019](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.019)
- [setup_trial_FS-6600_3.1.03011.zip.020](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.020)
- [setup_trial_FS-6600_3.1.03011.zip.021](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.021)
- [setup_trial_FS-6600_3.1.03011.zip.022](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.022)
- [setup_trial_FS-6600_3.1.03011.zip.023](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.023)
- [setup_trial_FS-6600_3.1.03011.zip.024](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.024)
- [setup_trial_FS-6600_3.1.03011.zip.025](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.025)
- [setup_trial_FS-6600_3.1.03011.zip.026](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.026)
- [setup_trial_FS-6600_3.1.03011.zip.027](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.027)
- [setup_trial_FS-6600_3.1.03011.zip.028](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.028)
- [setup_trial_FS-6600_3.1.03011.zip.029](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.029)
- [setup_trial_FS-6600_3.1.03011.zip.030](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.030)
- [setup_trial_FS-6600_3.1.03011.zip.031](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.031)
- [setup_trial_FS-6600_3.1.03011.zip.032](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.032)
- [setup_trial_FS-6600_3.1.03011.zip.033](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.033)
- [setup_trial_FS-6600_3.1.03011.zip.034](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.034)
- [setup_trial_FS-6600_3.1.03011.zip.035](https://github.com/Peter-Griffin66/analysis-workbench-archive/releases/download/meiya-fs6600-3.1.03011/setup_trial_FS-6600_3.1.03011.zip.035)

</details>
