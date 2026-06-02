# 运行说明

## 目录

源码位于：

```text
壳子代码/patent-intelligence
```

压缩包位于：

```text
壳子代码/patent-intelligence-lixiaogang-integrated-20260602.tar.gz
```

## 本地启动

```powershell
cd 壳子代码\patent-intelligence
Copy-Item .env.example .env.local
notepad .env.local
powershell -NoProfile -ExecutionPolicy Bypass -File .\start-local.ps1 -Port 8000 -HostAddress 127.0.0.1
```

访问地址：

```text
http://127.0.0.1:8000/
```

## API 配置

前端右上角设置入口可以配置本地 API token 和数据源。配置会写入 `.env.local`，不会在接口返回中明文展示。

## GitHub

仓库地址：https://github.com/Luogoing/lixiaogang-patent-intelligence-20260602

## 注意事项

- `.env.local` 不随提交包上传。
- `.venv`、运行日志和报告缓存不随 GitHub 上传。
- 如果缺少真实专利源，系统会给出证据不足或粗筛结论，不会把 demo 线索当作真实证据。
