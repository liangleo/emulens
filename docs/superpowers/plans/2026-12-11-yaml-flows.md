# 声明式 YAML 流程实现计划

- [x] 1. `tests/unit/test_adb_input.py`：`swipe` / `type_text` / `keyevent` 命令构造与校验
- [x] 2. `adb_input.py` 增加输入动作
- [x] 3. `tests/unit/test_flows.py` + `src/emulens/flows/runner.py`：解析、校验、变量替换、14 个动作（含 `flow`/`repeat`/`launch_app`/`clear_text`）、报告与失败截图
- [x] 4. `src/emulens/flows/cli.py` + `emulens-flow` 入口
- [x] 5. SDK `EmuLens.run_flow`
- [x] 6. 流程库：`store.py` 的 `list/read/write`（写入前校验、限制在 `flows/`）
- [x] 7. MCP：`run_flow`、`list_flows`、`read_flow`、`write_flow`
- [x] 8. 文档：`docs/flows.md`、api/mcp/README/AGENTS/CHANGELOG
- [x] 9. starwars 四段采集模板：`examples/flows/demo.yaml`
- [x] 10. 真实设备验证导航流程并产出报告
- [x] 11. 流程组合：`flow` 步骤（子流程继承变量、相对路径、循环检测）；starwars 拆分为 launch / login / register / tutorial / 231，老号 `capture-suite.yaml`、新号 `new-account-suite.yaml`
- [x] 12. 231 完整流程按 `rtplab/tools/capture/u2/flow.py` 重写（启动、登录、进房、四段、挂机升档、退出）