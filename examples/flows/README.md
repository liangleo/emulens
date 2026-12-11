# 示例流程模板

这里的文件会随仓库提交；安装脚本会把本目录复制到 `flows/example/`。
`flows/` 是本地运行库（不提交 Git），请把自己的项目流程放在 `flows/<项目>/` 下。

```bash
# 安装后运行示例
uv run emulens-flow flows/example/example-suite.yaml --serial <serial> --var name=demo

# 或直接运行模板
uv run emulens-flow examples/flows/example-suite.yaml --serial <serial>
```

模板演示了常用动作与组合方式；坐标按 720x1280 编写，运行时会按设备分辨率自动缩放。