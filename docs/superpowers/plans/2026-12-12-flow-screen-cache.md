# Flow 界面缓存实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让 YAML flow 在等待/断言/按文本点击时，用整屏+底部双哈希匹配 `flows/<project>/screens/` 中的参考截图，命中后复用参考图的 OCR 结果，跳过实时 OCR。

**Architecture:** 新增 `emulens.flows.screen_cache`，负责 dHash 指纹、参考图加载、双阈值匹配、懒加载 JSON 侧车与 region 过滤。`runner.py` 解析 `screens` 配置，在 `_poll` 的 OCR 路径接入；`tap.when_text` 与 `repeat.while_text` 始终实时 OCR。

**Tech Stack:** Python 3.12、OpenCV（已有依赖）、PyYAML、pytest、ruff。

**Spec:** `docs/superpowers/specs/2026-12-12-flow-screen-cache-design.md`

## Global Constraints

- 默认关闭：未配置 `screens` 或目录不存在时，行为与当前完全一致。
- 双哈希阈值默认：全屏 `match_distance=20`，底部 `band_distance=12`；dHash 为 64 位。
- 哈希前裁掉顶部 `int(height * 0.04)` 像素状态栏；底部区域取裁剪后高度的 55%–100%。
- 只匹配与实时截图相同宽高的参考图。
- 参考图 OCR 懒加载：首次命中才 OCR，并写 `<name>.json`；启动只算哈希。
- `tap.when_text`、`repeat.while_text` 不接入缓存。
- 流程步骤可用 `cache: false` 强制实时 OCR。
- 面向用户的错误信息用中文；模块使用 `from __future__ import annotations` 与 `pathlib.Path`。
- 不新增第三方依赖（`cv2`、`numpy` 已在依赖中）。
- 设计文档与计划文档不随任务提交；全部验收后按用户规则统一提交。
- 每个任务结束运行 `uv run pytest -q` 与 `uv run ruff check .`。

## Review Focus

- 参考集中存在高度相似界面（如商城 vs 兑换）时，不能命中错误参考图。
- 弹窗覆盖主界面但底部导航仍可见时，必须 miss 并回落实时 OCR。
- 设备分辨率与参考图尺寸不同，或参考图损坏时，不能匹配、不能崩溃。
- 侧车 JSON 损坏/只读目录/参考图被替换时，流程继续，必要时重新 OCR。
- `tap.when_text`、`repeat.while_text` 命中可缓存界面时，仍必须实时 OCR。

---

### Task 1: dHash 指纹

**Files:**
- Create: `src/emulens/flows/screen_cache.py`
- Test: `tests/unit/test_screen_cache.py`

**Interfaces:**
- Produces:
  - `STATUS_BAR_RATIO = 0.04`
  - `BAND_RANGE = (0.55, 1.0)`
  - `fingerprint(image: str | Path) -> tuple[int, int, int, int]`，返回 `(full_hash, band_hash, width, height)`
  - `hamming(a: int, b: int) -> int`

- [ ] **Step 1: 写失败测试**

在 `tests/unit/test_screen_cache.py` 写：

```python
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from emulens.flows.screen_cache import fingerprint, hamming


def _scene(path: Path, bottom_change: bool = False) -> Path:
    image = np.full((1280, 720, 3), 255, np.uint8)
    cv2.rectangle(image, (50, 200), (650, 400), (0, 0, 0), -1)
    cv2.rectangle(image, (0, 760), (720, 780), (0, 0, 0), -1)
    if bottom_change:
        cv2.rectangle(image, (10, 1000), (50, 1040), (0, 0, 0), -1)
    cv2.imwrite(str(path), image)
    return path


def test_fingerprint_ignores_status_bar(tmp_path: Path) -> None:
    first = _scene(tmp_path / "a.png")
    second = _scene(tmp_path / "b.png")
    image = cv2.imread(str(second))
    image[0:40, :] = 0
    cv2.imwrite(str(second), image)

    assert fingerprint(first)[:2] == fingerprint(second)[:2]


def test_fingerprint_detects_bottom_change(tmp_path: Path) -> None:
    base = fingerprint(_scene(tmp_path / "a.png"))
    changed = fingerprint(_scene(tmp_path / "b.png", bottom_change=True))

    assert base[0:2] != changed[0:2]
    assert hamming(base[1], changed[1]) > 0


def test_fingerprint_returns_image_size(tmp_path: Path) -> None:
    _, _, width, height = fingerprint(_scene(tmp_path / "a.png"))

    assert (width, height) == (720, 1280)


def test_hamming_counts_differing_bits() -> None:
    assert hamming(0b1010, 0b0011) == 2
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/unit/test_screen_cache.py -q`
Expected: FAIL，`ModuleNotFoundError: emulens.flows.screen_cache`

- [ ] **Step 3: 实现哈希**

`screen_cache.py` 中用 `cv2.imread(..., cv2.IMREAD_GRAYSCALE)` 读图；读不到时抛 `ValueError(f"无法读取截图：{path}")`。`_dhash(image, y0=0.0, y1=1.0)`：先裁顶部 4%，再按比例裁 `[y0, y1)`，`cv2.resize(..., (9, 8))`，按 `image[:, 1:] > image[:, :-1]` 逐位打包成 64 位整数。`fingerprint` 返回 `(_dhash(gray), _dhash(gray, *BAND_RANGE), width, height)`。`hamming` 用 `bin(a ^ b).count("1")`。

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run pytest tests/unit/test_screen_cache.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/emulens/flows/screen_cache.py tests/unit/test_screen_cache.py
git commit -m "feat: add screen dhash fingerprint"
```

---

### Task 2: 参考图加载与双阈值匹配

**Files:**
- Modify: `src/emulens/flows/screen_cache.py`
- Test: `tests/unit/test_screen_cache.py`

**Interfaces:**
- Consumes: Task 1 的 `fingerprint`、`hamming`
- Produces:
  - `ScreenReference`（frozen dataclass）：`name: str`、`path: Path`、`width: int`、`height: int`、`full_hash: int`、`band_hash: int`、`image_sha256: str`
  - `load_references(directory: Path) -> list[ScreenReference]`
  - `find_match(references: Sequence[ScreenReference], full_hash: int, band_hash: int, width: int, height: int, *, match_distance: int = 20, band_distance: int = 12) -> ScreenReference | None`

- [ ] **Step 1: 写失败测试**

追加：

```python
from pathlib import Path

from emulens.flows.screen_cache import ScreenReference, find_match, load_references


def _ref(name: str, full: int = 0, band: int = 0, width: int = 720, height: int = 1280):
    return ScreenReference(
        name=name,
        path=Path(f"{name}.png"),
        width=width,
        height=height,
        full_hash=full,
        band_hash=band,
        image_sha256="x",
    )


def test_match_requires_both_thresholds() -> None:
    ref = _ref("main")

    assert find_match([ref], 0b111, 0b0, 720, 1280) is ref
    assert find_match([ref], (1 << 21) - 1, 0, 720, 1280) is None
    assert find_match([ref], 0, (1 << 13) - 1, 720, 1280) is None


def test_match_requires_same_size() -> None:
    ref = _ref("main")

    assert find_match([ref], 0, 0, 1080, 1920) is None


def test_match_picks_nearest_full_hash() -> None:
    far = _ref("far", full=0b1111)
    near = _ref("near", full=0b1)

    assert find_match([far, near], 0, 0, 720, 1280) is near


def test_load_references_ignores_non_png(tmp_path: Path) -> None:
    _scene(tmp_path / "main.png")
    (tmp_path / "note.txt").write_text("x", encoding="utf-8")

    refs = load_references(tmp_path)

    assert [ref.name for ref in refs] == ["main"]
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/unit/test_screen_cache.py -q`
Expected: FAIL，`ScreenReference`/`find_match` 未定义

- [ ] **Step 3: 实现加载与匹配**

`load_references` 按文件名排序遍历 `*.png`，对每张调用 `fingerprint`，`name=path.stem`，`image_sha256=hashlib.sha256(path.read_bytes()).hexdigest()`。`find_match` 先过滤尺寸相同且 `hamming(full) <= match_distance and hamming(band) <= band_distance`，再按 `(full distance, name)` 取最小。

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run pytest tests/unit/test_screen_cache.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/emulens/flows/screen_cache.py tests/unit/test_screen_cache.py
git commit -m "feat: match screens with dual hashes"
```

---

### Task 3: 懒加载侧车、region 过滤与命中统计

**Files:**
- Modify: `src/emulens/flows/screen_cache.py`
- Test: `tests/unit/test_screen_cache.py`

**Interfaces:**
- Consumes: Task 2 的 `load_references`、`find_match`、`ScreenReference`
- Produces:
  - `ScreenCache`：
    - `from_config(cls, screens: Any, base_dir: Path) -> ScreenCache | None`
    - `lookup(self, image: str | Path, *, ocr_items: Callable[[Path], list[dict]], region: tuple[int, int, int, int] | None = None) -> tuple[list[dict] | None, str | None]`
    - `summary(self) -> dict[str, int]`，键为 `hits`、`misses`、`references`
  - 侧车路径：参考图 `main.png` → `main.json`；格式见设计文档。

- [ ] **Step 1: 写失败测试**

先在测试文件顶部补 `import pytest`，再追加：

```python
import json
import shutil

from emulens.flows.screen_cache import ScreenCache


def _items() -> list[dict]:
    return [
        {"text": "任务", "confidence": 0.99, "bbox": None, "center": [10, 10]},
        {"text": "商城", "confidence": 0.99, "bbox": None, "center": [500, 1200]},
    ]


def _cache_setup(tmp_path: Path):
    screens = tmp_path / "screens"
    screens.mkdir()
    _scene(screens / "main.png")
    live = tmp_path / "live.png"
    shutil.copy(screens / "main.png", live)
    cache = ScreenCache.from_config({"dir": "screens"}, tmp_path)
    assert cache is not None
    return cache, screens, live


def test_lookup_lazily_ocrs_reference_and_reuses_sidecar(tmp_path: Path) -> None:
    cache, screens, live = _cache_setup(tmp_path)
    calls: list[Path] = []

    def fake_ocr(path: Path) -> list[dict]:
        calls.append(Path(path))
        return _items()

    first, hit = cache.lookup(live, ocr_items=fake_ocr)
    second, hit_again = cache.lookup(live, ocr_items=fake_ocr)

    assert (hit, hit_again) == ("main", "main")
    assert first == second == _items()
    assert len(calls) == 1
    assert (screens / "main.json").is_file()
    assert cache.summary() == {"hits": 2, "misses": 0, "references": 1}


def test_lookup_filters_items_by_region(tmp_path: Path) -> None:
    cache, _, live = _cache_setup(tmp_path)

    items, hit = cache.lookup(
        live, ocr_items=lambda path: _items(), region=(0, 0, 100, 100)
    )

    assert hit == "main"
    assert [item["text"] for item in items] == ["任务"]


def test_lookup_misses_on_unknown_screen(tmp_path: Path) -> None:
    cache, _, _ = _cache_setup(tmp_path)
    other = tmp_path / "other.png"
    _scene(other, bottom_change=True)

    items, hit = cache.lookup(other, ocr_items=lambda path: _items())

    assert (items, hit) == (None, None)
    assert cache.summary()["misses"] == 1


def test_lookup_recovers_from_corrupt_sidecar(tmp_path: Path) -> None:
    cache, screens, live = _cache_setup(tmp_path)
    (screens / "main.json").write_text("not json", encoding="utf-8")
    calls: list[Path] = []

    def fake_ocr(path: Path) -> list[dict]:
        calls.append(Path(path))
        return _items()

    items, hit = cache.lookup(live, ocr_items=fake_ocr)

    assert hit == "main" and items == _items()
    assert len(calls) == 1
    assert json.loads((screens / "main.json").read_text(encoding="utf-8"))["items"]


def test_lookup_treats_ocr_failure_as_miss(tmp_path: Path) -> None:
    cache, _, live = _cache_setup(tmp_path)

    def fail(path: Path) -> list[dict]:
        raise RuntimeError("ocr down")

    assert cache.lookup(live, ocr_items=fail) == (None, None)
    assert cache.summary()["misses"] == 1


def test_lookup_reocrs_when_reference_image_changed(tmp_path: Path) -> None:
    _, screens, live = _cache_setup(tmp_path)
    calls: list[Path] = []

    def fake_ocr(path: Path) -> list[dict]:
        calls.append(Path(path))
        return _items()

    ScreenCache.from_config({"dir": "screens"}, tmp_path).lookup(live, ocr_items=fake_ocr)
    _scene(screens / "main.png", bottom_change=True)
    shutil.copy(screens / "main.png", live)

    cache = ScreenCache.from_config({"dir": "screens"}, tmp_path)
    _, hit = cache.lookup(live, ocr_items=fake_ocr)

    assert hit == "main"
    assert len(calls) == 2


def test_from_config_returns_none_without_directory(tmp_path: Path) -> None:
    assert ScreenCache.from_config(None, tmp_path) is None
    assert ScreenCache.from_config({"dir": "missing"}, tmp_path) is None


def test_from_config_rejects_bad_thresholds(tmp_path: Path) -> None:
    (tmp_path / "screens").mkdir()

    with pytest.raises(ValueError, match="match_distance"):
        ScreenCache.from_config({"match_distance": 65}, tmp_path)
    with pytest.raises(ValueError, match="band_distance"):
        ScreenCache.from_config({"band_distance": -1}, tmp_path)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/unit/test_screen_cache.py -q`
Expected: FAIL，`ScreenCache` 未定义

- [ ] **Step 3: 实现 ScreenCache**

- `from_config`：`screens is None` → `None`；非 dict → `ValueError("screens 必须是映射")`；`dir` 默认 `"screens"`，相对 `base_dir` 解析；目录不存在或没有 PNG → `None`；两个阈值必须是 `0..64` 的整数（`bool` 不算整数），否则 `ValueError`。
- 侧车加载：`schema_version == 1`、`image_sha256` 与参考图一致、宽高一致、`items` 是 list 才使用；否则返回 `None`。
- `lookup`：`fingerprint` 后 `find_match`；未命中 `misses += 1` 返回 `(None, None)`。命中后取侧车，缺失则调用 `ocr_items(ref.path)` 并原子写入（`path.with_suffix(".json")`，先写 `.tmp` 再 `os.replace`）。任一步抛异常按 miss 处理并 `misses += 1`。成功时 `hits += 1`，有 `region` 则按 `center` 落在区域内过滤，返回 `(items, ref.name)`。
- `summary` 返回 `{"hits": ..., "misses": ..., "references": len(self.references)}`。

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run pytest tests/unit/test_screen_cache.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/emulens/flows/screen_cache.py tests/unit/test_screen_cache.py
git commit -m "feat: add lazy screen cache with sidecar"
```

---

### Task 4: runner 配置校验与上下文接线

**Files:**
- Modify: `src/emulens/flows/runner.py:57-72`（`_validate`）, `:125-150`（`ctx` 与 `report` 初始化）
- Test: `tests/unit/test_flows.py`

**Interfaces:**
- Consumes: `ScreenCache.from_config`
- Produces: `ctx["screen_cache"]: ScreenCache | None`；`report["screen_cache"]` 在收尾时写入 summary。

- [ ] **Step 1: 写失败测试**

在 `tests/unit/test_flows.py` 追加：

```python
def test_screens_config_is_validated() -> None:
    base = {"name": "x", "steps": [{"action": "sleep", "seconds": 0}]}

    load_flow({**base, "screens": {"dir": "screens"}})
    load_flow({**base, "screens": {"match_distance": 20, "band_distance": 12}})

    for bad in ("screens", {"dir": ""}, {"match_distance": 65}, {"band_distance": -1}):
        with pytest.raises(FlowError, match="screens"):
            load_flow({**base, "screens": bad})
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/unit/test_flows.py::test_screens_config_is_validated -q`
Expected: FAIL（非法配置没有报错）

- [ ] **Step 3: 实现校验与 ctx**

`_validate` 中：`screens` 非空时必须是 dict；`dir` 若存在必须是非空字符串；`match_distance` / `band_distance` 若存在必须是 `0..64` 的 `int`（拒绝 `bool`）。错误消息以 `screens` 开头。

`run_flow` 在 `ctx` 构建后：

```python
try:
    screen_cache = ScreenCache.from_config(data.get("screens"), base_dir)
except ValueError as exc:
    raise FlowError(f"screens 配置错误：{exc}") from exc
ctx["screen_cache"] = screen_cache
```

收尾处（成功写入 `report["status"] = "success"` 之前、失败 `_write_report` 之前）都设置：

```python
report["screen_cache"] = (
    ctx["screen_cache"].summary() if ctx["screen_cache"] is not None else None
)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run pytest tests/unit/test_flows.py::test_screens_config_is_validated -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/emulens/flows/runner.py tests/unit/test_flows.py
git commit -m "feat: validate and load flow screens config"
```

---

### Task 5: 轮询接入缓存、旁路与报告

**Files:**
- Modify: `src/emulens/flows/runner.py:252-311`（`_ocr_items`、`_poll` 与四个处理器）、`:326-335`（`_handle_tap`）、`:391-409`（`_handle_repeat`）
- Test: `tests/unit/test_flows.py`

**Interfaces:**
- Consumes: Task 3 的 `ScreenCache.lookup`、Task 4 的 `ctx["screen_cache"]`
- Produces: `_ocr_items(step, ctx, *, use_cache: bool = True) -> tuple[list[dict], str | None]`；`_poll(...) -> tuple[list[dict], str | None]`；步骤 detail 可含 `cache_hit`。

- [ ] **Step 1: 写失败测试**

追加（复用 `stubs`，但覆盖截图桩以写入真实 PNG）：

```python
import shutil

import cv2
import numpy as np


def _write_scene(path: Path) -> None:
    image = np.full((1280, 720, 3), 255, np.uint8)
    cv2.rectangle(image, (50, 200), (650, 400), (0, 0, 0), -1)
    cv2.rectangle(image, (0, 760), (720, 780), (0, 0, 0), -1)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), image)


def _cache_flow(tmp_path: Path, screens: dict | None = None) -> dict:
    _write_scene(tmp_path / "screens" / "main.png")
    return {
        "name": "cache-flow",
        "screens": screens or {"dir": "screens"},
        "steps": [{"action": "wait_text", "keyword": "任务"}],
    }


def test_wait_text_uses_screen_cache(monkeypatch, stubs, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    engine = _use_engine(monkeypatch, [[_item("任务")]])
    live = tmp_path / "live.png"
    shutil.copy(tmp_path / "screens" / "main.png", live)
    monkeypatch.setattr(
        runner_module, "capture_screenshot", lambda serial, output, timeout=30: live
    )

    report = run_flow(_cache_flow(tmp_path), serial="emulator-5554")

    assert engine.calls == 0
    assert report["steps"][0]["detail"]["cache_hit"] == "main"
    assert report["screen_cache"] == {"hits": 1, "misses": 0, "references": 1}


def test_step_cache_false_bypasses_cache(monkeypatch, stubs, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    engine = _use_engine(monkeypatch, [[_item("任务")]])
    live = tmp_path / "live.png"
    shutil.copy(tmp_path / "screens" / "main.png", live)
    monkeypatch.setattr(
        runner_module, "capture_screenshot", lambda serial, output, timeout=30: live
    )
    flow = _cache_flow(tmp_path)
    flow["steps"][0]["cache"] = False

    report = run_flow(flow, serial="emulator-5554")

    assert engine.calls == 1
    assert "cache_hit" not in report["steps"][0]["detail"]


def test_tap_when_text_always_uses_live_ocr(monkeypatch, stubs, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    engine = _use_engine(monkeypatch, [[_item("确定")]])
    live = tmp_path / "live.png"
    shutil.copy(tmp_path / "screens" / "main.png", live)
    monkeypatch.setattr(
        runner_module, "capture_screenshot", lambda serial, output, timeout=30: live
    )
    flow = {
        "name": "when-text",
        "screens": {"dir": "screens"},
        "steps": [{"action": "tap", "x": 1, "y": 2, "when_text": "确定"}],
    }

    run_flow(flow, serial="emulator-5554")

    assert engine.calls == 1


def test_repeat_while_text_always_uses_live_ocr(monkeypatch, stubs, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    engine = _use_engine(monkeypatch, [[_item("任务")]])
    live = tmp_path / "live.png"
    shutil.copy(tmp_path / "screens" / "main.png", live)
    monkeypatch.setattr(
        runner_module, "capture_screenshot", lambda serial, output, timeout=30: live
    )
    flow = {
        "name": "repeat-while",
        "screens": {"dir": "screens"},
        "steps": [{
            "action": "repeat",
            "times": 1,
            "while_text": "任务",
            "steps": [{"action": "sleep", "seconds": 0}],
        }],
    }

    run_flow(flow, serial="emulator-5554")

    assert engine.calls == 1


def test_missing_screens_dir_keeps_behavior(monkeypatch, stubs, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    engine = _use_engine(monkeypatch, [[_item("任务")]])
    monkeypatch.setattr(
        runner_module,
        "capture_screenshot",
        lambda serial, output, timeout=30: Path(output),
    )
    flow = {
        "name": "no-screens",
        "screens": {"dir": "missing"},
        "steps": [{"action": "wait_text", "keyword": "任务"}],
    }

    report = run_flow(flow, serial="emulator-5554")

    assert engine.calls == 1
    assert report["screen_cache"] is None
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/unit/test_flows.py -q`
Expected: FAIL（`_ocr_items` 仍返回 list，`cache_hit` 缺失，`screen_cache` 缺失）

- [ ] **Step 3: 实现接入**

- `_ocr_items(step, ctx, *, use_cache=True) -> tuple[list[dict], str | None]`：先解析 `region`；截图；若 `use_cache` 且 `ctx["screen_cache"]` 存在且 `step.get("cache", True) is not False`，调用 `cache.lookup(image, region=region, ocr_items=lambda path: get_ocr_engine().predict(path, device={"serial": ctx["serial"]})["ocr"]["items"])`，命中（`hit is not None`）直接返回 `(items, hit)`。否则实时 `predict(image, device=..., region=region)`，返回 `(items, None)`。
- `_poll` 返回 `(matched, hit)`；四个处理器把 `cache_hit` 放进 detail（`{"matched": n, "cache_hit": hit}`，hit 为 `None` 时不加）。
- `_handle_tap` 的 `when_text` 与 `_handle_repeat` 的 `while_text` 调 `_ocr_items(step, ctx, use_cache=False)`，忽略第二个返回值。
- `_handle_tap_text` 经由 `_poll` 同样记录 `cache_hit`。

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run pytest tests/unit/test_flows.py -q`
Expected: PASS

- [ ] **Step 5: 全量验证**

Run: `uv run pytest -q && uv run ruff check .`
Expected: 全部 PASS，ruff 无问题

- [ ] **Step 6: Commit**

```bash
git add src/emulens/flows/runner.py tests/unit/test_flows.py
git commit -m "feat: use screen cache in flow polling"
```

---

### Task 6: 文档与示例

**Files:**
- Modify: `docs/flows.md`（新增「界面缓存」一节，位置在「分辨率适配」之后）
- Modify: `CHANGELOG.md`（`## [Unreleased]` 下 Added）
- Modify: `AGENTS.md`（`flows/` 代码地图一句）
- Test: 无（纯文档）

**Interfaces:**
- 无新增代码接口。

- [ ] **Step 1: 写文档**

`docs/flows.md` 覆盖：

- 目录：`flows/<project>/screens/<name>.png`，侧车 `<name>.json` 懒生成。
- 配置：

```yaml
screens:
  dir: screens
  match_distance: 20
  band_distance: 12
```

- 规则：整屏 dHash（裁状态栏）+ 底部 45% dHash 双阈值；同尺寸才匹配；首次命中才 OCR 参考图；`region` 会过滤缓存条目；`cache: false` 旁路；`tap.when_text` / `repeat.while_text` 不缓存；未命中回落实时 OCR；报告含 `cache_hit` 与 `screen_cache` 汇总。
- 参考图来源：从 `output/flows/` 的结束/失败截图或手动截图复制到 `screens/`，每个界面一张；界面改版后替换 PNG 即可。

`CHANGELOG.md` 的 Unreleased/Added 增加：“Flow screen cache: `screens` config matches reference screenshots with dual dHash and reuses their cached OCR results.”

`AGENTS.md` 的 flows 条目补充 `screen_cache.py`（双哈希 + 懒加载侧车）。

- [ ] **Step 2: 验证**

Run: `uv run pytest -q && uv run ruff check .`
Expected: 全部 PASS

- [ ] **Step 3: Commit**

```bash
git add docs/flows.md CHANGELOG.md AGENTS.md
git commit -m "docs: document flow screen cache"
```

---

## Self-Review

- **Spec coverage**：双哈希（Task 1）、参考加载/尺寸/双阈值/最近邻（Task 2）、懒加载侧车/受损恢复/region/统计（Task 3）、配置校验与 ctx（Task 4）、轮询接入/旁路/when_text/repeat/报告（Task 5）、文档（Task 6）。
- **Review Focus 对应测试**：相似界面误命中由双阈值逻辑测试覆盖（Task 2）；弹窗/不同界面 miss 由 `test_lookup_misses_on_unknown_screen`（Task 3）；尺寸不同由 `test_match_requires_same_size`（Task 2）；损坏侧车/OCR 失败由 Task 3 两个测试；when_text/repeat 旁路由 Task 5 两个测试。
- **类型一致性**：`fingerprint` 返回四元组；`find_match` 与 `ScreenReference` 字段在 Task 2/3/4 一致；`_ocr_items` 在 Task 5 改为二元组，所有调用点在 Task 5 内更新。
- **Review Focus 对应测试**：参考图替换后的重 OCR 由 `test_lookup_reocrs_when_reference_image_changed`（Task 3）覆盖。