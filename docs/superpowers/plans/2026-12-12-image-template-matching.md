# 图片模板匹配实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 增加 MCP `find_image` / `tap_image` / `crop_screenshot`，让 agent 能定位并点击无文字图标，并能自助从截图裁模板。

**Architecture:** 算法独立在 `emulens.vision.template`（灰度 `cv2.matchTemplate` + `TM_CCOEFF_NORMED`）；MCP 层只做路径校验、截图/点击编排和中文错误。模板与裁剪结果都限制在 `flows/` 内。

**Tech Stack:** Python 3.12、OpenCV（已有依赖）、FastMCP、pytest。

**Spec:** `docs/superpowers/specs/2026-12-12-image-template-matching-design.md`

## Global Constraints

- 所有模块 `from __future__ import annotations`，路径用 `pathlib.Path`。
- 面向用户/agent 的错误信息用中文，代码标识符用英文。
- 生成物只写 `output/`；模板写 `flows/<项目>/templates/`。
- 模板相对路径按 `flows/` 解析，且必须留在 `flows/` 内；只接受 `.png`。
- 阈值范围 `0 < threshold <= 1`，默认 `0.8`；未命中不点击。
- 不新增依赖；不新增脚手架。
- 每个任务先写失败测试，再实现；完成后 `uv run pytest` 与 `uv run ruff check .`。

## Review Focus

- 纯色模板 / 纯色截图：`CCOEFF_NORMED` 方差为 0 会退化 → 模板报错，截图返回未命中，不能出现 NaN confidence 或崩溃。
- 模板比截图大：报中文错误，不能触发 OpenCV 断言崩溃。
- 路径攻击：`../`、非 PNG、不存在、绝对路径越界 → 全部中文错误且不读文件。
- 裁剪区域：越界、宽高 ≤ 0、非整数 → 报错，不产出空图或越界切片。
- 阈值非法（0、负数、>1、NaN）→ 报错且不截图、不点击。

---

### Task 1: 模板匹配算法

**Files:**
- Create: `src/emulens/vision/template.py`
- Test: `tests/unit/test_template.py`

**Interfaces:**
- Consumes: `emulens.image_processor.load_image`
- Produces:
  - `validate_threshold(threshold: float) -> None`
  - `match_template(image_path: str | Path, template_path: str | Path, threshold: float = 0.8) -> dict | None`，命中返回 `{"confidence": float, "bbox": [x, y, w, h], "center": [cx, cy]}`

- [ ] **Step 1: 写失败测试**

`tests/unit/test_template.py`（用 numpy 生成确定性的彩色噪声图，从已知位置裁模板）：

```python
import cv2
import numpy as np
import pytest

from emulens.vision.template import match_template, validate_threshold


def _noise(path, width=300, height=200, seed=0):
    image = np.random.default_rng(seed).integers(0, 256, (height, width, 3), dtype=np.uint8)
    cv2.imwrite(str(path), image)
    return image


def test_match_finds_known_patch(tmp_path):
    image = _noise(tmp_path / "screen.png")
    template = image[60:110, 120:180].copy()
    cv2.imwrite(str(tmp_path / "t.png"), template)

    match = match_template(tmp_path / "screen.png", tmp_path / "t.png")

    assert match == {"confidence": 1.0, "bbox": [120, 60, 60, 50], "center": [150, 85]}


def test_returns_none_below_threshold(tmp_path):
    _noise(tmp_path / "screen.png", seed=1)
    _noise(tmp_path / "t.png", width=60, height=50, seed=2)
    assert match_template(tmp_path / "screen.png", tmp_path / "t.png", 0.99) is None


def test_rejects_template_larger_than_image(tmp_path):
    _noise(tmp_path / "screen.png", width=100, height=80)
    _noise(tmp_path / "t.png", width=200, height=100)
    with pytest.raises(ValueError, match="大于截图"):
        match_template(tmp_path / "screen.png", tmp_path / "t.png")


def test_rejects_flat_template(tmp_path):
    _noise(tmp_path / "screen.png")
    cv2.imwrite(str(tmp_path / "t.png"), np.full((40, 40, 3), 128, dtype=np.uint8))
    with pytest.raises(ValueError, match="纯色"):
        match_template(tmp_path / "screen.png", tmp_path / "t.png")


def test_flat_screenshot_is_no_match(tmp_path):
    cv2.imwrite(str(tmp_path / "screen.png"), np.full((200, 300, 3), 128, np.uint8))
    _noise(tmp_path / "t.png", width=40, height=40, seed=3)
    assert match_template(tmp_path / "screen.png", tmp_path / "t.png") is None


@pytest.mark.parametrize("value", [0, -0.1, 1.5, float("nan")])
def test_rejects_bad_threshold(tmp_path, value):
    with pytest.raises(ValueError, match="阈值"):
        validate_threshold(value)
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/unit/test_template.py -q`
Expected: ModuleNotFoundError / ImportError。

- [ ] **Step 3: 实现 `src/emulens/vision/template.py`**

签名与要点：
- `validate_threshold`: `not 0 < threshold <= 1` → `ValueError(f"阈值必须在 0 到 1 之间：{threshold}")`（NaN 天然不满足比较）
- `match_template`：`load_image` 读图 → `cv2.cvtColor(..., cv2.COLOR_BGR2GRAY)` → 尺寸检查（模板宽或高大于截图 → `ValueError(f"模板尺寸 {tw}x{th} 大于截图 {iw}x{ih}")`）→ 模板灰度 `std() < 1e-6` → `ValueError("模板图没有可区分的内容（纯色）")` → `cv2.matchTemplate(..., cv2.TM_CCOEFF_NORMED)` → `cv2.minMaxLoc`
- `max_val` 非有限（纯色截图导致 NaN/inf）→ 返回 `None`
- `max_val < threshold` → `None`
- 命中返回 `{"confidence": round(float(max_val), 4), "bbox": [int(x), int(y), int(tw), int(th)], "center": [int(x + tw // 2), int(y + th // 2)]}`

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/unit/test_template.py -q`
Expected: 全部 passed。

---

### Task 2: MCP `find_image` / `tap_image`

**Files:**
- Modify: `src/emulens/mcp_server.py`（导入、`_template_path`、两个工具、instructions）
- Test: `tests/unit/test_mcp_server.py`

**Interfaces:**
- Consumes: Task 1 的 `match_template` / `validate_threshold`；`emulens.adb_capture.capture_screenshot`；`emulens.adb_input.tap`；`_safe_serial`；`output_dir()`
- Produces:
  - `find_image(serial: str, template: str, threshold: float = 0.8) -> dict`
    `{serial, template, threshold, found, screenshot, match?}`
  - `tap_image(serial: str, template: str, threshold: float = 0.8) -> dict`
    `{serial, template, confidence, x, y, screenshot, status}`；未命中 `RuntimeError("未找到图片：<template>（阈值 <threshold>）")`
  - `_template_path(value: str) -> Path`：走 `_flow_asset_path`，再要求文件存在，错误 `模板不存在：<value>`

- [ ] **Step 1: 写失败测试**

在 `tests/unit/test_mcp_server.py` 追加（`EXPECTED` 集合同时加 `find_image`、`tap_image`）：

```python
def _real_png(path, width=200, height=120, seed=0):
    import cv2
    import numpy as np

    image = np.random.default_rng(seed).integers(0, 256, (height, width, 3), np.uint8)
    cv2.imwrite(str(path), image)
    return image


def test_find_image_matches_template(monkeypatch, tmp_path):
    import cv2
    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    template = flows / "starwars" / "templates" / "icon.png"
    template.parent.mkdir(parents=True)
    image = _real_png(tmp_path / "screen.png")
    cv2.imwrite(str(template), image[30:70, 50:110])
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))
    monkeypatch.setattr(
        server_module,
        "capture_screenshot",
        lambda serial, target: Path(target).write_bytes((tmp_path / "screen.png").read_bytes())
        or Path(target),
    )

    result = server_module.find_image("emulator-5554", "starwars/templates/icon.png")

    assert result["found"] is True
    assert result["match"]["bbox"] == [50, 30, 60, 40]
    assert result["screenshot"] == str(out / "emulator-5554.png")


def test_find_image_reports_miss(monkeypatch, tmp_path):
    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    template = flows / "templates" / "icon.png"
    template.parent.mkdir(parents=True)
    _real_png(tmp_path / "screen.png")
    _real_png(template, width=20, height=20, seed=9)
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))
    monkeypatch.setattr(
        server_module,
        "capture_screenshot",
        lambda serial, target: Path(target).write_bytes((tmp_path / "screen.png").read_bytes())
        or Path(target),
    )

    result = server_module.find_image("s", "templates/icon.png", 0.99)

    assert result["found"] is False
    assert "match" not in result


def test_find_image_validates_before_capture(monkeypatch, tmp_path):
    import pytest
    import emulens.mcp_server as server_module

    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(tmp_path / "flows"))
    calls = []
    monkeypatch.setattr(server_module, "capture_screenshot", lambda *a, **k: calls.append(a))

    with pytest.raises(ValueError, match="阈值"):
        server_module.find_image("s", "templates/icon.png", 0)
    assert calls == []


def test_tap_image_taps_center(monkeypatch, tmp_path):
    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module,
        "find_image",
        lambda serial, template, threshold=0.8: {
            "found": True,
            "template": "/flows/t.png",
            "screenshot": "/out/s.png",
            "match": {"confidence": 0.97, "center": [11, 22]},
        },
    )
    tapped = []
    monkeypatch.setattr(
        server_module, "adb_tap", lambda serial, x, y: tapped.append((serial, x, y))
    )

    result = server_module.tap_image("s", "templates/t.png")

    assert tapped == [("s", 11, 22)]
    assert result["x"] == 11 and result["y"] == 22 and result["confidence"] == 0.97


def test_tap_image_raises_when_missing(monkeypatch):
    import pytest
    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module,
        "find_image",
        lambda serial, template, threshold=0.8: {"found": False, "template": template},
    )
    with pytest.raises(RuntimeError, match="未找到图片"):
        server_module.tap_image("s", "templates/t.png")


def test_image_tools_reject_bad_template_paths(monkeypatch, tmp_path):
    import pytest
    import emulens.mcp_server as server_module

    flows = tmp_path / "flows"
    (flows / "templates").mkdir(parents=True)
    (flows / "templates" / "icon.jpg").write_bytes(b"x")
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    with pytest.raises(ValueError, match="flows 目录内"):
        server_module.find_image("s", "../escape.png")
    with pytest.raises(ValueError, match="必须是 PNG"):
        server_module.find_image("s", "templates/icon.jpg")
    with pytest.raises(ValueError, match="模板不存在"):
        server_module.find_image("s", "templates/missing.png")
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/unit/test_mcp_server.py -q`
Expected: AttributeError（工具不存在）。

- [ ] **Step 3: 实现**

- 导入：`from mcp.server.fastmcp import FastMCP, Image` 保持不变；新增 `from emulens.vision.template import match_template, validate_threshold`
- `_template_path` 实现见 Interfaces
- `find_image`：`validate_threshold` → `_template_path` → 截图到 `output_dir() / f"{_safe_serial(serial)}.png"` → `match_template` → 组装返回
- `tap_image`：调用 `find_image`（同模块函数）→ 未命中抛 `RuntimeError` → `adb_tap(serial, *mode["center"])` → 返回
- instructions 增加一句：`"图标等没有文字的元素用 find_image/tap_image 定位点击；模板先用 crop_screenshot 从截图裁出并存到 flows/<项目>/templates/。"`
- docstring 写清模板路径基与阈值默认值

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/unit/test_mcp_server.py -q`
Expected: 全部 passed。

---

### Task 3: MCP `crop_screenshot`

**Files:**
- Modify: `src/emulens/mcp_server.py`（`_asset_target` 抽取、`crop_screenshot` 工具）
- Test: `tests/unit/test_mcp_server.py`

**Interfaces:**
- Consumes: `_screenshot_path`、`normalize_region`、`image_processor.load_image/save_image`
- Produces:
  - `_asset_target(project: str, name: str, folder: str) -> Path`；`_reference_target(project, name)` 改为调用 `_asset_target(project, name, "screens")`
  - `crop_screenshot(source: str, region: list[int] | str, project: str, name: str) -> dict`
    `{source, path, region: [x, y, w, h], replaced}`，输出 `flows/<project>/templates/<name>.png`

- [ ] **Step 1: 写失败测试**

```python
def test_crop_screenshot_writes_template(monkeypatch, tmp_path):
    import cv2
    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    out.mkdir()
    image = _real_png(out / "shot.png", width=100, height=80)
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    result = server_module.crop_screenshot("shot.png", [10, 20, 30, 40], "starwars", "icon.png")

    target = flows / "starwars" / "templates" / "icon.png"
    assert result == {
        "source": str(out / "shot.png"),
        "path": str(target),
        "region": [10, 20, 30, 40],
        "replaced": False,
    }
    cropped = cv2.imread(str(target))
    assert (cropped == image[20:60, 10:40]).all()


def test_crop_screenshot_reports_overwrite_and_accepts_string_region(
    monkeypatch, tmp_path
):
    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    out.mkdir()
    _real_png(out / "shot.png", width=100, height=80)
    target = flows / "p" / "templates" / "icon.png"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"old")
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    result = server_module.crop_screenshot("shot.png", "0,0,10,10", "p", "icon")

    assert result["replaced"] is True
    assert result["region"] == [0, 0, 10, 10]


def test_crop_screenshot_rejects_bad_regions_and_names(monkeypatch, tmp_path):
    import pytest
    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    out.mkdir()
    _real_png(out / "shot.png", width=100, height=80)
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    with pytest.raises(ValueError, match="超出图片范围"):
        server_module.crop_screenshot("shot.png", [90, 0, 30, 10], "p", "icon")
    with pytest.raises(ValueError, match="大于 0"):
        server_module.crop_screenshot("shot.png", [0, 0, 0, 10], "p", "icon")
    with pytest.raises(ValueError, match="文件名"):
        server_module.crop_screenshot("shot.png", [0, 0, 10, 10], "p", "../icon")
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/unit/test_mcp_server.py -q`
Expected: AttributeError。

- [ ] **Step 3: 实现**

- 抽取 `_asset_target(project, name, folder)`（原 `_reference_target` 的校验与路径逻辑，`screens`/`templates` 作为参数）
- `crop_screenshot`：`_screenshot_path(source)` → `load_image` → `normalize_region(region)` → 校验宽高 `> 0`（`裁剪区域宽高必须大于 0`）与越界（`裁剪区域超出图片范围：<region>（图片 <w>x<h>）`）→ `_asset_target(project, name, "templates")` → `replaced` → `save_image(image[y:y+h, x:x+w], target)` → 返回
- 导入 `from emulens.image_processor import load_image, save_image`
- docstring 说明「只裁剪保存，不改 YAML/侧车」

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/unit/test_mcp_server.py -q`
Expected: 全部 passed。

---

### Task 4: 文档、全量验证与真机验收

**Files:**
- Modify: `docs/mcp.md`、`AGENTS.md`、`README.md`、`README.zh-CN.md`、`CHANGELOG.md`
- Test: 全量

- [ ] **Step 1: 文档**

- `docs/mcp.md` 工具表新增 `find_image`、`tap_image`、`crop_screenshot` 三行（参数、返回、模板路径限制）
- `AGENTS.md`：工具列表加三个名字；代码地图加 `src/emulens/vision/template.py` 一句
- README 工具数 23 → 26（英文 `twenty-six`）
- `CHANGELOG.md` Unreleased 加三条 Added

- [ ] **Step 2: 全量验证**

Run: `uv run pytest -q && uv run ruff check .`
Expected: 全部通过，ruff 无问题。

- [ ] **Step 3: 真机验收**

1. `list_devices` 取 serial；`capture_screen` 截当前画面到 `output/`
2. 选一个稳定图标区域，`crop_screenshot` 裁到 `flows/<项目>/templates/`
3. `find_image` 对当前画面应命中，坐标与裁剪区域一致、confidence 接近 1
4. `tap_image` 点击后截图确认界面有预期变化
5. 用 `read_screenshot` 复核命中位置

- [ ] **Step 4: 等待用户确认后提交**

提交信息建议：`feat: add template matching tools (find_image/tap_image/crop_screenshot)`
设计/计划文档按约定在所有验收通过后一并提交。