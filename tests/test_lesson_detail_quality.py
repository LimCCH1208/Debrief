from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest


def _complete_content() -> str:
    body = """## 0. 从这里开始
这是第一课，我们先从程序怎样等待真实结果开始，为后面的执行顺序打下基础。

## 1. 你将学会
学完后，你能看到 await 时说出程序正在等什么，以及结果回来后哪一行继续执行。

## 2. 它是什么 (用类比复盘)
把它想成餐厅出单：服务员把订单交给厨房后，不会假装菜已经做好，而是等厨房回传成品。
- 服务员手里的订单 → 代码中的任务对象
- 厨房处理订单的动作 → 异步任务在后台执行
- 菜品送回前台 → await 取得结果后继续下一步
类比只帮助建立直觉，真正执行规则是：await 暂停当前任务，直到被等待的对象给出结果。

## 3. 用法逐步拆
例子 1：先看最小等待关系。代码遇到 await fetch() 时，当前任务停在这里，fetch 完成后结果交给 result。执行后，result 装的是 fetch 返回的值。你可以这样判断：先找 await 右侧是谁，再找左侧谁接结果。

例子 2：如果前一行先创建任务，下一行再 await task，创建只代表工作已登记，await 才是等待结果的时刻。执行后，程序从 await 的下一行继续。你可以这样判断：创建和等待是两个动作，不要看见 create 就认为结果已经回来。

例子 3：连续等待两个任务时，代码会按写下的等待点逐个取得结果。因为每个结果都只属于对应的任务，所以执行后，first 和 second 分别保存各自返回值。你可以这样判断：沿赋值箭头逐行追踪，不要把两个返回值混在一起。

这三个例子从单个等待、创建后等待，再到多个等待逐层增加一个变化。真正运行时，关键不是记住术语，而是能指出暂停位置、被等待对象和恢复位置。面对自己的项目，也先做同样三步：圈出 await，读取右侧调用，再观察下一行如何使用返回值。

## 4. 你的项目里在哪用了
在 app.py 第 2 行，trace = await agent.read_history(project) 等待历史读取完成，再把结果交给 trace。这里的证据同时给出了等待对象、接收变量和后续用途。你可以先遮住答案，预测 trace 会在什么时候获得值，再回到代码验证。

## 5. 容易踩的坑
第一，不要把 await 理解成让整个程序停住，它只暂停当前异步任务。第二，不要忽略返回值去了哪里；等到了结果却没有保存或使用，后续代码仍然拿不到它。第三，看到 async 定义不代表函数已经运行，调用和等待仍是独立步骤。

## 6. 关键点总结
- await 等待一个结果
- 暂停的是当前任务
- 返回值交给左侧变量
- 下一行在结果到达后继续
"""
    return body + "\n" + ("回到证据，先预测，再运行验证，最后用自己的话解释为什么。" * 14)


def _valid_data() -> dict:
    return {
        "content_md": _complete_content(),
        "user_code_refs": [
            {"file": "app.py", "lines": [2], "why_relevant": "这里真实等待项目历史"}
        ],
        "exercises": [
            {
                "type": "describe_state",
                "checkpoint_role": "understanding",
                "concept_refs": ["await"],
                "intro": "任务从等待中变为已完成后，变量最后保存什么状态？",
                "code": 'task_status = "等待中"\ntask_status = "已完成"',
                "expected_output": "task_status 最后保存“已完成”",
                "hint": "按赋值顺序看同一个变量最后一次收到什么值",
                "explanation": (
                    "先看 task_status 装入“等待中”，再看第二行用“已完成”覆盖旧值，"
                    "所以最终状态是已完成。常见错误是只看第一行，没有继续执行到最后。"
                ),
            },
            {
                "type": "mcq",
                "checkpoint_role": "transfer",
                "concept_refs": ["await"],
                "intro": "换到加载个人资料的新场景，哪一步最能证明你知道等待结束后从哪里继续？",
                "code": "profile = await load_profile()\nrender(profile)",
                "options": [
                    "A. 只指出 await 单词",
                    "B. 指出资料加载完成后执行 render(profile)",
                    "C. 说整个程序永远暂停",
                    "D. 忽略 profile 的来源",
                ],
                "expected_output": "B",
                "hint": "回看暂停位置、等待对象和恢复位置",
                "explanation": "先等 load_profile 完成，返回值再交给 profile，所以随后才执行 render(profile)。",
            },
        ],
    }


def test_quality_gate_rejects_a_thin_lesson() -> None:
    from debrief.engine.curriculum_planner import (
        LessonDetail,
        LessonSpec,
        lesson_detail_quality_issues,
    )

    issues = lesson_detail_quality_issues(
        LessonDetail(content_md="await 就像等外卖。"),
        LessonSpec(id="l1", title="等待", part=2),
    )

    assert "课程正文不足 800 字，无法构成完整微课" in issues
    assert "生活类比没有完成角色、动作、结果三行映射" in issues
    assert "缺少三个递进示例" in issues
    assert "没有可验证练习" in issues


def test_quality_gate_rejects_python_assignment_as_always_true_claim() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] += (
        "\n把 `==` 写成 `=`：写错会导致条件永远为真或报错。"
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="条件判断", part=1, concept_refs=["if"]),
    )

    assert "Python 条件赋值错误被误说成条件永远为真" in issues


def test_quality_gate_rejects_none_return_annotation_as_result_claim() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] += (
        "\n比如看到 `def capture() -> None:`，你知道它执行后会返回一个结果。"
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="从 capture 看懂函数",
            part=2,
            concept_refs=["函数", "返回值", "capture"],
        ),
    )

    assert "标注为 -> None 的函数被误说成会返回结果" in issues


def test_quality_gate_accepts_none_return_annotation_explained_as_none() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] += (
        "\n`def capture() -> None:` 表示它不会返回业务结果；"
        "调用完成后得到 `None`。"
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="从 capture 看懂函数",
            part=2,
            concept_refs=["函数", "返回值", "capture"],
        ),
    )

    assert "标注为 -> None 的函数被误说成会返回结果" not in issues


def test_quality_gate_rejects_print_before_output_has_been_taught() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = data["content_md"].replace(
        "例子 1：先看最小等待关系。",
        '例子 1：先看最小等待关系。\n```python\nprint("开始")\n```\n',
    )
    detail = _lesson_detail_from_data(data)
    spec = LessonSpec(id="l1", title="等待", part=1, concept_refs=["await"])

    blocked = lesson_detail_quality_issues(
        detail,
        spec,
        output_taught=False,
    )
    allowed = lesson_detail_quality_issues(
        detail,
        spec,
        output_taught=True,
    )

    assert "课程示例提前使用了尚未学习的 print()" in blocked
    assert "课程示例提前使用了尚未学习的 print()" not in allowed


def test_cached_python_lesson_repairs_assignment_condition_misconception() -> None:
    from debrief.engine.curriculum_planner import (
        LessonDetail,
        _repair_known_python_teaching_errors,
    )

    detail = LessonDetail(
        content_md="把 `==` 写成 `=`：写错会导致条件永远为真或报错。"
    )

    assert _repair_known_python_teaching_errors(detail)
    assert "永远为真" not in detail.content_md
    assert "通常会直接触发 SyntaxError" in detail.content_md


def test_quality_gate_rejects_fixed_sys_path_first_entry_claim() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] += (
        "\n`sys.path` 的第一个元素通常是空字符串，代表当前目录。"
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="理解 sys.path",
            part=2,
            concept_refs=["sys.path"],
        ),
    )

    assert "sys.path 首项被误说成通常固定为空字符串" in issues


def test_cached_python_lesson_repairs_sys_path_first_entry_claim() -> None:
    from debrief.engine.curriculum_planner import (
        LessonDetail,
        _repair_known_python_teaching_errors,
    )

    detail = LessonDetail(
        content_md=(
            "`sys.path` 的第一个元素通常是空字符串，代表当前目录。"
        )
    )

    assert _repair_known_python_teaching_errors(detail)
    assert "运行脚本时通常是脚本所在目录" in detail.content_md
    assert "python -c" in detail.content_md
    assert "表示当前工作目录" in detail.content_md


def test_quality_gate_rejects_pyproject_dependency_misconceptions() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] += (
        "\n`pyproject.toml` 记录项目依赖。"
        "\nPython 在运行你的项目前，会先读这份清单，自动安装依赖。"
        "\n`[dependencies]` 是一个“表头”，下面写包名。"
        "\n`>=6.6.*` 这种通配符在 TOML 里不标准。"
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="看懂项目依赖",
            part=2,
            concept_refs=["dependencies", "toml"],
        ),
    )

    assert "pyproject.toml 被误说成 Python 运行前自动安装依赖" in issues
    assert "dependencies 被误说成独立的 [dependencies] 表" in issues
    assert "Python 依赖版本规则被误说成 TOML 语法规则" in issues


def test_cached_python_lesson_repairs_pyproject_dependency_misconceptions() -> None:
    from debrief.engine.curriculum_planner import (
        LessonDetail,
        _repair_known_python_teaching_errors,
    )

    detail = LessonDetail(content_md=(
        '比如看到 `"PySide6>=6.6"`，你知道它告诉 Python：'
        '“运行这个项目前，必须装好 PySide6，版本至少 6.6。”\n'
        "Python 在运行你的项目前，会先读这份清单，自动去“零件仓库”"
        "（PyPI，Python 包索引）把列出的包下载安装好。\n"
        "- 零件列表 → `[dependencies]` 下面的条目\n"
        "- 仓库管理员按单备货 → `pip install` 读取 `pyproject.toml` 并安装依赖\n"
        "`[dependencies]` 是一个“表头”，下面每一行都是一个字符串，"
        "写明了需要的包名和版本要求。\n"
        "`>=6.6.*` 这种通配符在 TOML 里不标准，可能报错。\n"
        "列表里的每一项都必须用双引号括起来，"
        "写成 `PySide6>=6.6` 会语法错误。\n"
        "- 缺依赖程序无法启动"
    ))

    assert _repair_known_python_teaching_errors(detail)
    assert "直接运行 `python main.py` 不会自动安装缺失依赖" in detail.content_md
    assert "`[project]` 表里的 `dependencies = [...]` 字段" in detail.content_md
    assert "`pip install .` 或 `uv sync`" in detail.content_md
    assert "不存在独立" not in detail.content_md
    assert "Python 依赖版本说明符的规则" in detail.content_md
    assert "必须是 TOML 字符串" in detail.content_md
    assert "缺依赖会在导入时暴露" in detail.content_md
    assert "`[dependencies]` 是一个“表头”" not in detail.content_md
    assert "在 TOML 里不标准" not in detail.content_md


def test_quality_gate_rejects_command_entry_metadata_misconceptions() -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] += (
        "\n`[project.entry-points]` 不是标准写法。"
        "\n模块路径写错或函数不存在都会报 `ModuleNotFoundError`。"
        "\n你的入口文件是 `demo/__main__.py`。"
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="gui-scripts 怎么创建命令",
            part=2,
            concept_refs=["gui-scripts", "entry point"],
            user_code_refs=[
                CodeRef(file="pyproject.toml", lines=[5]),
                CodeRef(file="src/demo/__main__.py", lines=[1]),
            ],
        ),
    )

    assert "[project.entry-points] 被误说成非标准项目元数据" in issues
    assert "模块不存在和入口函数不存在被误说成同一种异常" in issues
    assert "项目模块名被武断换算成了错误的源码相对路径" in issues


def test_quality_gate_rejects_class_misconceptions_and_thin_progression() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] += (
        "\n方法定义时第一个参数必须是 `self`。"
        "\n类里面的函数叫方法，第一个参数固定写 `self`。"
        "\n方法定义里第一个参数必须写 `self`。"
        "\n最后 `print(my_cup)` 打印出这个对象的内存地址。"
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="class",
            title="class 类与对象",
            part=3,
            concept_refs=["class", "object", "instance", "method"],
        ),
    )

    assert "self 被误说成 Python 语法强制的参数名" in issues
    assert "对象默认显示被误说成真实内存地址" in issues
    assert "类与对象属于复杂概念，至少需要五道递进验证" in issues


def test_cached_class_lesson_repairs_self_and_object_display_claims() -> None:
    from debrief.engine.curriculum_planner import (
        Exercise,
        LessonDetail,
        LessonSpec,
        _repair_known_python_teaching_errors,
        lesson_detail_quality_issues,
    )

    exercise = Exercise(
        type="cloze",
        intro="补全方法参数。",
        code="def introduce(___):\n    print(self.name)",
        expected_output="self",
        hint="方法定义时第一个参数必须是什么？它代表调用方法的那个对象。",
        explanation=(
            "Python 规定实例方法的第一个参数必须明确写出，"
            "且习惯上命名为 `self`。"
        ),
    )
    detail = LessonDetail(
        content_md=(
            "最后 `print(my_cup)` 打印出这个对象的内存地址。\n"
            "注意方法定义时第一个参数必须是 `self`，"
            "它代表“调用这个方法的那个具体对象”。\n"
            "类里面的函数叫方法，第一个参数固定写 `self`，"
            "它会在调用时自动接收对象本身。\n"
            "方法定义里第一个参数必须写 `self`，虽然调用时不用传，"
            "但定义时漏掉会导致调用出错。\n"
            "方法定义第一个参数是 `self`。\n"
            "- 定义方法时忘记写 `self` 参数：`def fill():` 会报错，"
            "因为 Python 需要知道这个方法是属于哪个对象的。\n"
            "- `方法` 是类里的函数，第一个参数必须是 `self`"
        ),
        exercise=exercise,
        exercises=[exercise],
    )

    assert _repair_known_python_teaching_errors(detail)
    assert "打印出这个对象的内存地址" not in detail.content_md
    assert "显示对象的默认表示" in detail.content_md
    assert "`self` 本身不是保留字" in detail.content_md
    assert "固定写 `self`" not in detail.content_md
    assert "第一个参数必须写 `self`" not in detail.content_md
    assert "通常按约定命名为 `self`" in detail.content_md
    assert "参数数量不匹配" in detail.content_md
    assert "通常命名为 `self`" in detail.content_md
    assert "按约定写成什么" in detail.exercises[0].hint
    assert "Python 会把实例传给" in detail.exercises[0].explanation
    issues = lesson_detail_quality_issues(
        detail,
        LessonSpec(
            id="class",
            title="class 类与对象",
            part=3,
            concept_refs=["class", "object", "instance", "method"],
        ),
    )
    assert "self 被误说成 Python 语法强制的参数名" not in issues
    assert "对象默认显示被误说成真实内存地址" not in issues


def test_quality_gate_rejects_toml_as_python_runtime_exercise() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["exercises"][0].update(
        {
            "type": "predict_output",
            "intro": "这条命令会调用什么？",
            "code": '[project.gui-scripts]\ngreet = "hello.cli:say_hello"',
            "expected_output": "导入 hello.cli 模块并调用 say_hello() 函数",
        }
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="gui-scripts 怎么创建命令",
            part=2,
            concept_refs=["gui-scripts", "entry point"],
        ),
    )

    assert any(
        "TOML 配置，不是可执行 Python" in issue
        for issue in issues
    )


def test_quality_gate_allows_wrong_file_path_as_an_explicit_counterexample() -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] += (
        "\n把模块路径写成文件路径：`demo/__main__.py` 是错的，"
        "正确写法是 `demo.__main__`。"
        "\n- 模块路径写错会报 `ModuleNotFoundError`。"
        "\n- 函数名写错会报 `AttributeError`。"
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="gui-scripts 怎么创建命令",
            part=2,
            concept_refs=["gui-scripts", "entry point"],
            user_code_refs=[
                CodeRef(file="pyproject.toml", lines=[5]),
                CodeRef(file="src/demo/__main__.py", lines=[1]),
            ],
        ),
    )

    assert "项目模块名被武断换算成了错误的源码相对路径" not in issues
    assert "模块不存在和入口函数不存在被误说成同一种异常" not in issues


def test_grounded_command_lesson_repairs_positive_guessed_src_path() -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonDetail,
        LessonSpec,
        _repair_bound_python_source_paths,
    )

    detail = LessonDetail(content_md=(
        "入口函数在 `demo/__main__.py` 里。\n"
        "但模块名不能写成文件路径：`demo/__main__.py` 是错的。"
    ))
    spec = LessonSpec(
        id="l1",
        title="命令入口",
        user_code_refs=[
            CodeRef(file="src/demo/__main__.py", lines=[1]),
        ],
    )

    assert _repair_bound_python_source_paths(detail, spec)
    assert "入口函数在 `src/demo/__main__.py` 里" in detail.content_md
    assert "`demo/__main__.py` 是错的" in detail.content_md


def test_cached_python_lesson_repairs_command_entry_misconceptions() -> None:
    from debrief.engine.curriculum_planner import (
        LessonDetail,
        _repair_known_python_teaching_errors,
    )

    detail = LessonDetail(content_md=(
        "`[project.entry-points]` 不是标准写法。\n"
        "右边 `\"debrief.__main__:main\"` 必须对应真实存在的文件和函数，"
        "否则运行时会报 `ModuleNotFoundError`。"
    ))

    assert _repair_known_python_teaching_errors(detail)
    assert "用于自定义入口点分组" in detail.content_md
    assert "`AttributeError`" in detail.content_md


def test_quality_gate_accepts_common_numbered_example_headings() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = (
        data["content_md"]
        .replace("例子 1：", "### 示例一：")
        .replace("例子 2：", "**示例 2：**")
        .replace("例子 3：", "- **例子三：**")
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="等待",
            part=2,
            concept_refs=["await"],
            user_code_refs=[],
        ),
    )

    assert "缺少三个递进示例" not in issues
    assert "三个递进示例没有逐一展示运行结果或状态变化" not in issues
    assert "三个递进示例没有逐一教会独立判断方法" not in issues


def test_quality_gate_accepts_ordered_worked_example_headings() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = (
        data["content_md"]
        .replace("例子 1：", "### 第一个例子：")
        .replace("例子 2：", "**第二步：**")
        .replace("例子 3：", "3. **多个等待点：**")
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="等待",
            part=2,
            concept_refs=["await"],
        ),
    )

    assert "缺少三个递进示例" not in issues
    assert "三个递进示例没有逐一展示运行结果或状态变化" not in issues
    assert "三个递进示例没有逐一解释结果是怎样推出来的" not in issues


def test_quality_gate_accepts_equivalent_code_rule_and_order_reasoning() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = data["content_md"].replace(
        "类比只帮助建立直觉，真正执行规则是：await 暂停当前任务，直到被等待的对象给出结果。",
        "这个类比只是帮助你建立直觉，实际代码运行规则仍是：await 暂停当前任务，直到被等待的对象给出结果。",
    ).replace(
        "因为每个结果都只属于对应的任务，所以执行后，first 和 second 分别保存各自返回值。",
        "第一行取得 first 对应的结果，第二行取得 second 对应的结果，最后两个变量分别保存各自返回值。",
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="等待",
            part=2,
            concept_refs=["await"],
        ),
    )

    assert "生活类比没有明确回到真实代码规则" not in issues
    assert "三个递进示例没有逐一解释结果是怎样推出来的" not in issues


def test_quality_gate_accepts_natural_observable_result_phrases() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = (
        data["content_md"]
        .replace("执行后，result 装的是 fetch 返回的值。", "运行后，result 会接住 fetch 返回的值。")
        .replace("执行后，程序从 await 的下一行继续。", "运行结果是程序从 await 的下一行继续。")
        .replace("所以执行后，first 和 second 分别保存各自返回值。", "所以最后得到 first 和 second 各自保存对应返回值。")
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="等待",
            part=2,
            concept_refs=["await"],
        ),
    )

    assert "三个递进示例没有逐一展示运行结果或状态变化" not in issues


def test_quality_gate_accepts_full_natural_explanations_without_fixed_connectors() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = data["content_md"].replace(
        "因为每个结果都只属于对应的任务，所以执行后，first 和 second 分别保存各自返回值。你可以这样判断：沿赋值箭头逐行追踪，不要把两个返回值混在一起。",
        "每个等待位置对应自己的任务。执行后，first 和 second 分别保存各自返回值。两个变量不会交换内容。你可以这样判断：沿赋值箭头逐行追踪，确认每个名字接住哪个结果。",
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="等待",
            part=2,
            concept_refs=["await"],
        ),
    )

    assert "三个递进示例没有逐一解释结果是怎样推出来的" not in issues


def test_quality_gate_accepts_execution_order_as_an_observable_result() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = (
        data["content_md"]
        .replace(
            "执行后，程序从 await 的下一行继续。",
            "Python 先执行第一行，x 装 5；再执行第二行，y 装 10。顺序就是从上到下。",
        )
        .replace(
            "所以执行后，first 和 second 分别保存各自返回值。",
            "Python 从第一行开始执行，然后第二行，最后执行第三行。每一行按顺序发生。",
        )
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="等待",
            part=2,
            concept_refs=["await"],
        ),
    )

    assert "三个递进示例没有逐一展示运行结果或状态变化" not in issues


def test_generated_lesson_uses_only_scanner_verified_code_references() -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _ground_generated_lesson_detail,
        _lesson_detail_from_data,
    )

    data = _valid_data()
    data["user_code_refs"] = [
        {
            "file": "invented.py",
            "lines": [1],
            "why_relevant": "模型猜测的证据",
        },
    ]
    detail = _lesson_detail_from_data(data)
    spec = LessonSpec(
        id="l1",
        title="等待",
        part=2,
        concept_refs=["await"],
        user_code_refs=[
            CodeRef(
                file="main.py",
                lines=[5],
                why_relevant="程序入口",
            ),
        ],
    )

    assert _ground_generated_lesson_detail(detail, spec) is True
    assert [(ref.file, ref.lines) for ref in detail.user_code_refs] == [
        ("main.py", [5]),
    ]
    assert "`main.py` 第 5 行" in detail.content_md
    assert "invented.py" not in detail.content_md


def test_generated_project_section_uses_local_code_not_model_speculation(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _ground_generated_lesson_detail,
        _lesson_detail_from_data,
        _numbered_lesson_section,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        "from debrief.__main__ import main\n\n"
        'if __name__ == "__main__":\n'
        "    raise SystemExit(main())\n",
        encoding="utf-8",
    )
    data = _valid_data()
    data["content_md"] = data["content_md"].replace(
        "在 app.py 第 2 行，trace = await agent.read_history(project) 等待历史读取完成，再把结果交给 trace。这里的证据同时给出了等待对象、接收变量和后续用途。你可以先遮住答案，预测 trace 会在什么时候获得值，再回到代码验证。",
        "在 main.py 第 4 行，main() 很可能会调用 print() 输出内容。",
    )
    detail = _lesson_detail_from_data(data)
    spec = LessonSpec(
        id="l1",
        title="print 让程序说话",
        part=1,
        concept_refs=["print", "function_call", "output"],
        user_code_refs=[
            CodeRef(
                file="main.py",
                lines=[4],
                why_relevant="项目入口中的函数调用",
            )
        ],
    )

    assert _ground_generated_lesson_detail(
        detail,
        spec,
        project_path=str(project),
        language="Python",
    )

    section = _numbered_lesson_section(detail.content_md, 4)
    assert "很可能" not in section
    assert "raise SystemExit(main())" in section
    assert "`main.py` · 第 4 行" in section
    assert "项目入口中的函数调用" in section
    assert "片段没有出现的函数、调用或运行结果，不视为已经证实" in section


def test_quality_gate_rejects_speculation_in_project_evidence() -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = data["content_md"].replace(
        "在 app.py 第 2 行，trace = await agent.read_history(project) 等待历史读取完成，再把结果交给 trace。这里的证据同时给出了等待对象、接收变量和后续用途。你可以先遮住答案，预测 trace 会在什么时候获得值，再回到代码验证。",
        "在 app.py 第 2 行，这个调用很可能会在内部继续读取网络数据。",
    )
    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="等待",
            part=2,
            concept_refs=["await"],
            user_code_refs=[CodeRef(file="app.py", lines=[2])],
        ),
    )

    assert "项目证据段包含无法由代码片段直接证明的推测" in issues


def test_quality_gate_rejects_calling_a_later_entry_anchor_the_first_code() -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = data["content_md"].replace(
        "在 app.py 第 2 行，trace = await agent.read_history(project) 等待历史读取完成，再把结果交给 trace。这里的证据同时给出了等待对象、接收变量和后续用途。你可以先遮住答案，预测 trace 会在什么时候获得值，再回到代码验证。",
        "打开 `main.py` 第 14 行。这是第一行实际代码，程序启动后最先执行。你可以先预测入口守卫何时成立，再回到代码验证。",
    )
    data["user_code_refs"] = [
        {
            "file": "main.py",
            "lines": [14],
            "why_relevant": "脚本入口守卫",
        },
    ]
    spec = LessonSpec(
        id="l1",
        title="程序入口",
        part=1,
        concept_refs=["entry_point"],
        user_code_refs=[
            CodeRef(
                file="main.py",
                lines=[14],
                why_relevant="脚本入口守卫",
            ),
        ],
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        spec,
        is_first_lesson=True,
    )

    assert "项目入口讲解把证据行误说成文件最先执行的代码" in issues


def test_quality_gate_still_rejects_short_answer_only_examples() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = data["content_md"].replace(
        "例子 2：如果前一行先创建任务，下一行再 await task，创建只代表工作已登记，await 才是等待结果的时刻。执行后，程序从 await 的下一行继续。你可以这样判断：创建和等待是两个动作，不要看见 create 就认为结果已经回来。",
        "例子 2：执行后，答案是下一行。你可以这样判断：记住答案。",
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(
            id="l1",
            title="等待",
            part=2,
            concept_refs=["await"],
        ),
    )

    assert "三个递进示例没有逐一解释结果是怎样推出来的" in issues


def test_quality_gate_rejects_a_fake_previous_lesson_for_first_quest() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = data["content_md"].replace(
        "## 0. 从这里开始\n"
        "这是第一课，我们先从程序怎样等待真实结果开始，为后面的执行顺序打下基础。",
        "## 0. 接上一课\n上一课我们确认了代码会按顺序执行。",
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1),
        is_first_lesson=True,
    )

    assert "第一课必须用“从这里开始”，不能伪造上一课" in issues
    assert "第一课虚构了不存在的上一课" in issues


def test_quality_gate_requires_continuous_section_four_for_part_one() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = data["content_md"].replace(
        "## 4. 你的项目里在哪用了\n"
        "在 app.py 第 2 行，trace = await agent.read_history(project) 等待历史读取完成，"
        "再把结果交给 trace。这里的证据同时给出了等待对象、接收变量和后续用途。"
        "你可以先遮住答案，预测 trace 会在什么时候获得值，再回到代码验证。\n\n",
        "",
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1),
    )

    assert "缺少课程段落: ## 4." in issues


def test_quality_gate_requires_part_one_to_cite_available_project_evidence() -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["user_code_refs"] = []
    data["content_md"] = data["content_md"].replace(
        "在 app.py 第 2 行，",
        "在项目代码里，",
    )
    spec = LessonSpec(
        id="l1",
        title="先找到程序入口",
        part=1,
        user_code_refs=[CodeRef(file="app.py", lines=[2])],
    )

    issues = lesson_detail_quality_issues(_lesson_detail_from_data(data), spec)

    assert "没有把课程落回用户项目代码证据" in issues
    assert "项目讲解没有在正文中标出真实文件和行号" in issues


def test_quality_gate_rejects_examples_without_a_result_and_reasoning_loop() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = data["content_md"].replace(
        "执行后，程序从 await 的下一行继续。你可以这样判断：",
        "程序稍后继续。",
    )
    data["content_md"] = data["content_md"].replace(
        "执行后，first 和 second 分别保存各自返回值。你可以这样判断：",
        "两个任务都会完成。",
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1),
    )

    assert "三个递进示例没有逐一展示运行结果或状态变化" in issues
    assert "三个递进示例没有逐一教会独立判断方法" in issues


def test_quality_gate_checks_each_example_instead_of_global_marker_counts() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = data["content_md"].replace(
        "例子 2：如果前一行先创建任务，下一行再 await task，创建只代表工作已登记，await 才是等待结果的时刻。执行后，程序从 await 的下一行继续。你可以这样判断：创建和等待是两个动作，不要看见 create 就认为结果已经回来。",
        "例子 2：这里再放三个全局标记凑数：执行后，执行后，执行后。你可以这样判断：只看答案。",
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1),
    )

    assert "三个递进示例没有逐一解释结果是怎样推出来的" in issues


def test_quality_gate_rejects_obvious_mechanical_repetition() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = data["content_md"].replace(
        "执行后，result 装的是 fetch 返回的值。",
        "执行后，执行后，result 装的是 fetch 返回的值。",
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1),
    )

    assert "课程正文出现明显的机械重复表达" in issues


def test_quality_gate_rejects_answer_only_explanations() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["exercises"][0]["explanation"] = "答案就是 trace。"

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1),
    )

    assert "练习 1 的错因解释没有给出可复现的推理步骤" in issues


def test_quality_gate_requires_two_progressive_checks() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["exercises"] = data["exercises"][:1]

    assert "少于两道递进验证，无法确认用户真正理解" in lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1),
    )


def test_quality_gate_requires_explicit_understanding_and_transfer_roles() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["exercises"][0].pop("checkpoint_role")
    data["exercises"][1]["checkpoint_role"] = "practice"

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1),
    )

    assert "第一道检查点没有标记为理解验证" in issues

    data = _valid_data()
    data["exercises"][-1]["checkpoint_role"] = "practice"
    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1),
    )

    assert "最后一道检查点没有标记为新场景迁移验证" in issues


def test_quality_gate_requires_each_exercise_to_bind_a_current_concept() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["exercises"][0].pop("concept_refs")

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1, concept_refs=["await"]),
    )

    assert "练习 1 没有标明正在验证的本关概念" in issues


def test_quality_gate_rejects_exercise_concepts_from_another_lesson() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["exercises"][1]["concept_refs"] = ["function_call"]

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1, concept_refs=["await"]),
    )

    assert "练习 2 绑定了本关之外的概念: function_call" in issues


def test_quality_gate_accepts_normalized_current_concept_bindings() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["exercises"][0]["concept_refs"] = ["async-await"]
    data["exercises"][1]["concept_refs"] = ["Async Await"]

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1, concept_refs=["async_await"]),
    )

    assert not any("绑定" in issue or "概念" in issue for issue in issues)


def test_quality_gate_ignores_runtime_repair_and_review_checkpoints() -> None:
    from debrief.engine.curriculum_planner import (
        Exercise,
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    detail = _lesson_detail_from_data(_valid_data())
    detail.exercises.extend([
        Exercise(
            checkpoint_role="repair",
            repair_for=1,
            user_answer="B",
            grade="correct",
        ),
        Exercise(
            checkpoint_role="review",
            review=True,
            user_answer="B",
            grade="correct",
        ),
    ])

    assert lesson_detail_quality_issues(
        detail,
        LessonSpec(id="l1", title="等待", part=1),
    ) == []


def test_quality_gate_rejects_contradictory_multi_blank_cloze() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["exercises"][-1] = {
        "type": "cloze",
        "checkpoint_role": "transfer",
        "concept_refs": ["await"],
        "intro": "我们想让 `result` 最后保存数字 8，横线处填什么变量名？",
        "code": "x = 5\n___ = x\nprint(___)",
        "expected_output": "x",
        "hint": "看等号左边",
        "explanation": "先看赋值目标，再看打印读取的名字，所以可以确定答案。",
    }

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1, concept_refs=["await"]),
    )

    assert "练习 2 的填空题必须且只能包含一个 ___ 占位符" in issues
    assert "练习 2 的题干目标变量与标准答案冲突" in issues


def test_cached_variable_lesson_repairs_only_unanswered_bad_cloze() -> None:
    from debrief.engine.curriculum_planner import (
        Exercise,
        LessonDetail,
        LessonSpec,
        _repair_unanswered_variable_cloze,
    )

    answered = Exercise(
        type="predict_output",
        user_answer="你好",
        grade="correct",
        feedback="实际输出一致",
        runtime_status="passed",
    )
    bad_transfer = Exercise(
        type="cloze",
        checkpoint_role="transfer",
        intro="我们想让 `result` 最后装着数字 8，横线处该填什么变量名？",
        code="x = 5\ny = 3\n___ = x\ny = 8\nprint(___ + y)",
        expected_output="x",
        hint="旧提示",
        explanation="先看 x，再看 y，所以填写 x。",
    )
    detail = LessonDetail(exercise=answered, exercises=[answered, bad_transfer])

    assert _repair_unanswered_variable_cloze(
        detail,
        LessonSpec(
            id="lesson_03",
            title="变量",
            concept_refs=["variable", "assignment", "value"],
        ),
    )
    assert answered.user_answer == "你好"
    assert answered.grade == "correct"
    assert answered.runtime_status == "passed"
    assert bad_transfer.intro == (
        "我们想创建变量 `result`，让它保存数字 8。横线处该填什么变量名？"
    )
    assert bad_transfer.code == "___ = 8\nprint(result)"
    assert bad_transfer.expected_output == "result"


def test_role_migration_corrects_legacy_runtime_checkpoint_roles() -> None:
    from debrief.engine.curriculum_planner import Exercise, _normalize_checkpoint_roles

    exercises = [
        Exercise(checkpoint_role="understanding", user_answer="入口", grade="correct"),
        Exercise(checkpoint_role="transfer"),
        Exercise(
            checkpoint_role="transfer",
            repair_for=1,
            user_answer="B",
            grade="correct",
        ),
        Exercise(checkpoint_role="transfer", review=True, user_answer="复习答案"),
    ]

    assert _normalize_checkpoint_roles(exercises)
    assert [exercise.checkpoint_role for exercise in exercises] == [
        "understanding", "transfer", "repair", "review",
    ]
    assert exercises[0].user_answer == "入口"
    assert exercises[2].grade == "correct"
    assert exercises[3].user_answer == "复习答案"


def test_role_migration_repairs_valid_but_unfinishable_root_roles() -> None:
    from debrief.engine.curriculum_planner import Exercise, _normalize_checkpoint_roles

    exercises = [
        Exercise(
            checkpoint_role="practice",
            user_answer="入口先运行",
            grade="correct",
        ),
        Exercise(
            checkpoint_role="understanding",
            user_answer="换到新场景仍从入口开始",
            grade="correct",
        ),
    ]

    assert _normalize_checkpoint_roles(exercises)
    assert [exercise.checkpoint_role for exercise in exercises] == [
        "understanding", "transfer",
    ]
    assert [exercise.user_answer for exercise in exercises] == [
        "入口先运行", "换到新场景仍从入口开始",
    ]
    assert [exercise.grade for exercise in exercises] == ["correct", "correct"]


def test_quality_gate_rejects_transfer_that_reuses_worked_example() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    transfer = data["exercises"][-1]
    transfer["intro"] = "换个问法：程序遇到“创建任务”和“等待结果”时，哪一步才拿到结果？"
    transfer["code"] = ""

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", part=1),
    )

    assert "迁移检查复用了正文示例，没有换到新的代码或生活场景" in issues


def test_generated_transfer_reuse_is_replaced_with_project_evidence(tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _lesson_detail_from_data,
        _repair_unanswered_reused_transfer,
        lesson_detail_quality_issues,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text(
        "route = build_route()\n",
        encoding="utf-8",
    )
    data = _valid_data()
    transfer = data["exercises"][-1]
    transfer["intro"] = "换个问法：程序遇到“创建任务”和“等待结果”时，哪一步才拿到结果？"
    transfer["code"] = ""
    detail = _lesson_detail_from_data(data)
    spec = LessonSpec(
        id="l1",
        title="等待项目历史",
        part=2,
        concept_refs=["await"],
        user_code_refs=[
            CodeRef(
                file="app.py",
                lines=[1],
                why_relevant="项目从这里建立复盘路线",
            )
        ],
    )

    assert _repair_unanswered_reused_transfer(detail, spec, str(project))
    assert detail.exercises[-1].type == "describe_state"
    assert "`app.py` 第 1 行" in detail.exercises[-1].intro
    assert (
        "迁移检查复用了正文示例，没有换到新的代码或生活场景"
        not in lesson_detail_quality_issues(detail, spec)
    )


def test_quality_gate_accepts_a_complete_beginner_lesson() -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    spec = LessonSpec(
        id="l1",
        title="等待项目历史",
        part=2,
        user_code_refs=[CodeRef(file="app.py", lines=[2])],
    )

    assert lesson_detail_quality_issues(_lesson_detail_from_data(_valid_data()), spec) == []


def test_quality_gate_rejects_python_checkpoint_blocked_by_sandbox() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["exercises"][0]["code"] = (
        "import threading\n"
        "lock = threading.Lock()\n"
        "print(lock.acquire(blocking=False))"
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", concept_refs=["await"]),
    )

    assert "练习 1 的 Python 代码会被安全沙箱拦截: threading" in issues


def test_blocked_runtime_check_can_become_a_read_only_mcq() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _convert_blocked_runtime_checks_to_read_only_mcq,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["exercises"][0]["code"] = (
        'with open("state.txt", encoding="utf-8") as handle:\n'
        "    task_status = handle.read()"
    )
    detail = _lesson_detail_from_data(data)

    converted = _convert_blocked_runtime_checks_to_read_only_mcq(detail)

    assert converted == [(1, "open")]
    exercise = detail.exercises[0]
    assert exercise.type == "mcq"
    assert exercise.expected_output == "A"
    assert exercise.options[0] == "A. task_status 最后保存“已完成”"
    assert len(exercise.options) == 4
    assert "不会在本机执行受限的 open 调用" in exercise.intro
    assert "open(" in exercise.code
    assert lesson_detail_quality_issues(
        detail,
        LessonSpec(id="l1", title="等待", concept_refs=["await"]),
    ) == []


def test_quality_gate_rejects_unrunnable_top_level_await() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["exercises"][0]["code"] = "trace = await agent.read_history(project)"

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", concept_refs=["await"]),
    )

    assert (
        "练习 1 的 Python 代码无法运行: "
        "Python 语法错误（第 1 行：await 不能直接写在练习最外层）"
    ) in issues


def test_quality_gate_rejects_unrunnable_javascript_checkpoint(
    monkeypatch,
) -> None:
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["exercises"][0]["code"] = "const value = ;"
    monkeypatch.setattr(
        curriculum_planner,
        "exercise_syntax_issue",
        lambda _code, language: (
            "JavaScript 语法错误（第 1 行：代码结构不完整或符号位置不正确）"
            if language == "JavaScript"
            else None
        ),
    )

    issues = lesson_detail_quality_issues(
        _lesson_detail_from_data(data, "JavaScript"),
        LessonSpec(id="l1", title="等待", concept_refs=["await"]),
    )

    assert (
        "练习 1 的 JavaScript 代码无法运行: "
        "JavaScript 语法错误（第 1 行：代码结构不完整或符号位置不正确）"
    ) in issues


def test_quality_gate_accepts_mcq_explanation_that_compares_options() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["exercises"][-1]["explanation"] = (
        "选项 B 符合等待结束后继续执行的规则。"
        "A 只指出单词，没有说明恢复位置；C 错把当前任务说成整个程序；"
        "D 忽略了 profile 的来源。"
    )

    assert lesson_detail_quality_issues(
        _lesson_detail_from_data(data),
        LessonSpec(id="l1", title="等待", concept_refs=["await"]),
    ) == []


def test_cache_keeps_a_complete_beginner_lesson(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        _lesson_detail_from_data,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text(
        "\ntrace = await agent.read_history(project)\n",
        encoding="utf-8",
    )
    detail = _lesson_detail_from_data(_valid_data())
    curriculum = Curriculum(
        project_id=31,
        project_path=str(project),
        generated_at="2026-07-28T00:00:00",
        skeleton=[
            LessonSpec(
                id="lesson-1",
                title="等待真实结果",
                status="current",
                concept_refs=["await"],
                user_code_refs=[
                    CodeRef(
                        file="app.py",
                        lines=[2],
                        why_relevant="这里真实等待项目历史",
                    )
                ],
            )
        ],
        details={"lesson-1": detail},
    )
    assert save_curriculum(curriculum) is True

    loaded = load_curriculum(31)

    assert loaded is not None
    loaded_detail = loaded.details["lesson-1"]
    assert "## 0. 从这里开始" in loaded_detail.content_md
    assert "trace = await agent.read_history(project)" in loaded_detail.content_md
    assert "`app.py` · 第 2 行" in loaded_detail.content_md
    assert "片段没有出现的函数、调用或运行结果，不视为已经证实" in (
        loaded_detail.content_md
    )
    assert "这里的证据同时给出了等待对象" not in loaded_detail.content_md
    assert loaded_detail.exercises[0].concept_refs == ["await"]
    assert loaded.recovery_activity == {}


def test_quality_gate_rejects_model_invented_project_evidence() -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["user_code_refs"] = [
        {"file": "invented.py", "lines": [99], "why_relevant": "模型猜测"}
    ]
    spec = LessonSpec(
        id="l1",
        title="等待项目历史",
        part=2,
        user_code_refs=[CodeRef(file="app.py", lines=[2])],
    )

    issues = lesson_detail_quality_issues(_lesson_detail_from_data(data), spec)

    assert "课程引用了项目扫描未提供的文件或行号" in issues


def test_quality_gate_requires_visible_file_and_line_evidence() -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] = data["content_md"].replace("app.py 第 2 行", "项目代码里")
    spec = LessonSpec(
        id="l1",
        title="等待项目历史",
        part=2,
        user_code_refs=[CodeRef(file="app.py", lines=[2])],
    )

    issues = lesson_detail_quality_issues(_lesson_detail_from_data(data), spec)

    assert "项目讲解没有在正文中标出真实文件和行号" in issues


def test_generation_retries_once_when_first_lesson_cannot_teach(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        generate_lesson_detail,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text(
        "async def replay(agent, project):\n"
        "    trace = await agent.read_history(project)\n"
        "    return trace\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    responses = [
        {"content_md": "await 就像等外卖。", "exercises": []},
        _valid_data(),
    ]

    class _Router:
        config = SimpleNamespace(model="test/provider-model")

        async def ask_with_messages(self, messages, **kwargs):
            payload = responses.pop(0)
            yield json.dumps(payload, ensure_ascii=False)

    curriculum = Curriculum(
        project_id=1,
        project_path=str(project),
        generated_at="2026-07-12T00:00:00",
        skeleton=[
            LessonSpec(
                id="l1",
                title="等待项目历史",
                part=2,
                concept_refs=["await"],
                user_code_refs=[CodeRef(file="app.py", lines=[2])],
            )
        ],
    )
    events: list[dict] = []

    detail = asyncio.run(
        generate_lesson_detail(_Router(), curriculum, "l1", progress=events.append)
    )

    assert detail is not None
    assert responses == []
    assert "## 0. 从这里开始" in detail.content_md
    assert "## 6. 关键点总结" in detail.content_md
    assert "trace = await agent.read_history(project)" in detail.content_md
    assert "`app.py` · 第 2 行" in detail.content_md
    assert "片段没有出现的函数、调用或运行结果，不视为已经证实" in (
        detail.content_md
    )
    assert any(event["title"] == "教学质量校验未通过，正在自动重做" for event in events)


def test_generation_uses_manifest_fence_for_project_evidence(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        generate_lesson_detail,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "pyproject.toml").write_text(
        "[project]\ndependencies = [\"requests>=2.28\"]\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))

    class _Router:
        config = SimpleNamespace(model="test/provider-model")

        def __init__(self) -> None:
            self.messages: list[dict] = []

        async def ask_with_messages(self, messages, **kwargs):
            self.messages = messages
            yield json.dumps(_valid_data(), ensure_ascii=False)

    router = _Router()
    curriculum = Curriculum(
        project_id=1,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        language="Python",
        skeleton=[
            LessonSpec(
                id="l1",
                title="等待项目依赖准备完成",
                part=2,
                concept_refs=["await"],
                user_code_refs=[
                    CodeRef(file="pyproject.toml", lines=[2])
                ],
            )
        ],
    )

    detail = asyncio.run(
        generate_lesson_detail(router, curriculum, "l1", persist=False)
    )

    assert detail is not None
    request = router.messages[1]["content"]
    assert "### pyproject.toml\n```toml" in request
    assert "### pyproject.toml\n```python" not in request
    assert "```toml\n   1" in detail.content_md


def test_deepseek_lesson_retry_replaces_unrunnable_top_level_await(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        generate_lesson_detail,
    )

    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    blocked = _valid_data()
    blocked["exercises"][0]["code"] = "trace = await agent.read_history(project)"
    repaired = _valid_data()
    responses = [blocked, repaired]

    class _Router:
        config = SimpleNamespace(model="deepseek/deepseek-chat")

        def __init__(self) -> None:
            self.calls: list[dict] = []

        async def ask_with_messages(self, messages, **kwargs):
            self.calls.append({"messages": messages, **kwargs})
            yield json.dumps(responses.pop(0), ensure_ascii=False)

    router = _Router()
    curriculum = Curriculum(
        project_id=1,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        skeleton=[
            LessonSpec(
                id="l1",
                title="看懂异步任务何时完成",
                part=1,
                concept_refs=["await"],
            )
        ],
    )

    detail = asyncio.run(generate_lesson_detail(router, curriculum, "l1"))

    assert detail is not None
    assert len(router.calls) == 2
    initial_prompt = router.calls[0]["messages"][1]["content"]
    repair_prompt = router.calls[1]["messages"][1]["content"]
    assert "即使本关正文讲 asyncio" in initial_prompt
    assert 'type="mcq"' in initial_prompt
    assert "await 不能直接写在练习最外层" in repair_prompt
    assert "不得依赖项目中的 agent、project、load_trace" in repair_prompt
    assert '`code: ""`' in repair_prompt
    assert detail.exercises[0].code == repaired["exercises"][0]["code"]


def test_generation_converts_valid_blocked_runtime_check_without_model_retry(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        generate_lesson_detail,
        lesson_detail_quality_issues,
    )

    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    blocked = _valid_data()
    blocked["exercises"][0]["code"] = "import sys\nprint(sys.version_info.major)"
    blocked["exercises"][0]["expected_output"] = "3"
    responses = [blocked]

    class _Router:
        config = SimpleNamespace(model="deepseek/deepseek-v4-pro")

        def __init__(self) -> None:
            self.calls: list[dict] = []

        async def ask_with_messages(self, messages, **kwargs):
            self.calls.append({"messages": messages, **kwargs})
            yield json.dumps(responses.pop(0), ensure_ascii=False)

    router = _Router()
    spec = LessonSpec(
        id="l1",
        title="看懂资源状态",
        part=1,
        concept_refs=["await"],
    )
    curriculum = Curriculum(
        project_id=1,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        skeleton=[spec],
    )
    events: list[dict] = []

    detail = asyncio.run(
        generate_lesson_detail(
            router,
            curriculum,
            "l1",
            progress=events.append,
            persist=False,
        )
    )

    assert detail is not None
    assert len(router.calls) == 1
    assert responses == []
    assert detail.exercises[0].type == "mcq"
    assert detail.exercises[0].expected_output == "A"
    assert detail.exercises[0].options[0] == "A. 3"
    assert lesson_detail_quality_issues(detail, spec) == []
    assert any(
        event["title"] == "受限练习已转换为只读判断题"
        for event in events
    )


def test_generation_does_not_salvage_a_thin_lesson_with_blocked_code(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        generate_lesson_detail,
    )

    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    blocked = _valid_data()
    blocked["content_md"] = "只有一句话。"
    blocked["exercises"][0]["code"] = (
        'with open("state.txt", encoding="utf-8") as handle:\n'
        "    task_status = handle.read()"
    )
    responses = [blocked, blocked, blocked]

    class _Router:
        config = SimpleNamespace(model="deepseek/deepseek-v4-pro")

        async def ask_with_messages(self, messages, **kwargs):
            yield json.dumps(responses.pop(0), ensure_ascii=False)

    curriculum = Curriculum(
        project_id=1,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        skeleton=[
            LessonSpec(
                id="l1",
                title="看懂资源状态",
                part=1,
                concept_refs=["await"],
            )
        ],
    )

    detail = asyncio.run(
        generate_lesson_detail(
            _Router(),
            curriculum,
            "l1",
            persist=False,
        )
    )

    assert detail is None
    assert responses == []


def test_generation_uses_a_final_targeted_retry_before_recovery(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        generate_lesson_detail,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text(
        "async def replay(agent, project):\n"
        "    trace = await agent.read_history(project)\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    responses = [
        {"content_md": "第一份不完整课程", "exercises": []},
        {"content_md": "第二份仍不完整课程", "exercises": []},
        _valid_data(),
    ]

    class _Router:
        config = SimpleNamespace(model="test/provider-model")

        def __init__(self) -> None:
            self.calls: list[dict] = []

        async def ask_with_messages(self, messages, **kwargs):
            self.calls.append({"messages": messages, **kwargs})
            yield json.dumps(responses.pop(0), ensure_ascii=False)

    router = _Router()
    curriculum = Curriculum(
        project_id=1,
        project_path=str(project),
        generated_at="2026-07-28T00:00:00",
        skeleton=[
            LessonSpec(
                id="l1",
                title="等待项目历史",
                part=2,
                concept_refs=["await"],
                user_code_refs=[CodeRef(file="app.py", lines=[2])],
            )
        ],
    )
    events: list[dict] = []

    detail = asyncio.run(
        generate_lesson_detail(router, curriculum, "l1", progress=events.append)
    )

    assert detail is not None
    assert responses == []
    assert len(router.calls) == 3
    assert any(
        event["title"] == "自动重做仍未通过，正在最后重试"
        for event in events
    )
    assert "课程正文不足 800 字" in router.calls[2]["messages"][1]["content"]


def test_generation_retries_truncated_json_with_compact_output_budget(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        generate_lesson_detail,
    )

    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    valid_json = json.dumps(_valid_data(), ensure_ascii=False)
    responses = [valid_json[:-1], valid_json]

    class _Router:
        config = SimpleNamespace(
            model="deepseek/deepseek-v4-pro",
            max_tokens=4096,
            model_max_output_tokens=0,
        )

        def __init__(self) -> None:
            self.calls: list[dict] = []

        async def ask_with_messages(self, messages, **kwargs):
            self.calls.append({"messages": messages, **kwargs})
            yield responses.pop(0)

    router = _Router()
    curriculum = Curriculum(
        project_id=1,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        skeleton=[
            LessonSpec(
                id="l1",
                title="看懂异步等待",
                part=1,
                concept_refs=["await"],
            )
        ],
    )

    detail = asyncio.run(generate_lesson_detail(router, curriculum, "l1"))

    assert detail is not None
    assert len(router.calls) == 2
    initial_prompt = router.calls[0]["messages"][1]["content"]
    repair_prompt = router.calls[1]["messages"][1]["content"]
    assert "当前请求可用输出上限约 4096 tokens" in initial_prompt
    assert "content_md 控制在 800-1000 个中文字符" in initial_prompt
    assert "上次响应在 JSON 闭合前结束" in repair_prompt
    assert "从头返回一个更短" in repair_prompt


def test_generation_bounds_the_whole_lesson_stage(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        CurriculumModelError,
        LessonSpec,
        generate_lesson_detail,
    )

    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DEBRIEF_LESSON_DETAIL_TIMEOUT_SECONDS", "0.03")

    class _Router:
        config = SimpleNamespace(
            model="deepseek/deepseek-v4-pro",
            max_tokens=4096,
            model_max_output_tokens=0,
        )

        async def ask_with_messages(self, messages, **kwargs):
            await asyncio.sleep(0.2)
            yield json.dumps(_valid_data(), ensure_ascii=False)

    curriculum = Curriculum(
        project_id=1,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        skeleton=[
            LessonSpec(
                id="l1",
                title="看懂异步等待",
                part=1,
                concept_refs=["await"],
            )
        ],
    )

    with pytest.raises(CurriculumModelError) as captured:
        asyncio.run(generate_lesson_detail(_Router(), curriculum, "l1"))

    assert captured.value.kind == "timeout"
    assert captured.value.stage == "lesson_detail"


def test_generation_fills_omitted_verified_evidence_without_retry(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        generate_lesson_detail,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text(
        "async def replay(agent, project):\n"
        "    trace = await agent.read_history(project)\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    payload = _valid_data()
    payload["user_code_refs"] = []
    payload["content_md"] = payload["content_md"].replace(
        "在 app.py 第 2 行，",
        "在项目代码里，",
    )
    responses = [payload]

    class _Router:
        config = SimpleNamespace(model="test/provider-model")

        async def ask_with_messages(self, messages, **kwargs):
            yield json.dumps(responses.pop(0), ensure_ascii=False)

    curriculum = Curriculum(
        project_id=1,
        project_path=str(project),
        generated_at="2026-07-21T00:00:00",
        skeleton=[LessonSpec(
            id="l1",
            title="等待项目历史",
            part=1,
            concept_refs=["await"],
            user_code_refs=[CodeRef(
                file="app.py",
                lines=[2],
                why_relevant="真实等待项目历史",
            )],
        )],
    )

    detail = asyncio.run(generate_lesson_detail(_Router(), curriculum, "l1"))

    assert detail is not None
    assert responses == []
    assert detail.user_code_refs == [CodeRef(
        file="app.py",
        lines=[2],
        why_relevant="真实等待项目历史",
    )]
    assert "`app.py` · 第 2 行" in detail.content_md
    assert "trace = await agent.read_history(project)" in detail.content_md


def test_external_model_repairs_invalid_lesson_json_without_switching_provider(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        generate_lesson_detail,
    )

    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    responses = ["not-json", json.dumps(_valid_data(), ensure_ascii=False)]

    class _Router:
        config = SimpleNamespace(model="gemini/gemini-2.5-pro")

        def __init__(self):
            self.calls: list[dict] = []

        async def ask_with_messages(self, messages, **kwargs):
            self.calls.append({"messages": messages, **kwargs})
            yield responses.pop(0)

    router = _Router()
    curriculum = Curriculum(
        project_id=2,
        project_path=str(project),
        generated_at="2026-07-13T00:00:00",
        skeleton=[
            LessonSpec(
                id="l1",
                title="等待项目历史",
                part=1,
                concept_refs=["await"],
            )
        ],
    )

    detail = asyncio.run(generate_lesson_detail(router, curriculum, "l1"))

    assert detail is not None
    assert responses == []
    assert len(router.calls) == 2
    assert all(call.get("model") is None for call in router.calls)
    assert all(
        "本模型的生成风格" in call["messages"][0]["content"]
        for call in router.calls
    )
    assert "输出不是可解析的 JSON 对象" in router.calls[1]["messages"][1]["content"]


def test_invalid_lesson_json_redacts_model_output_in_logs(monkeypatch) -> None:
    from debrief.engine import curriculum_planner

    class _Router:
        config = SimpleNamespace(model="test/provider-model")

        async def ask_with_messages(self, messages, **kwargs):
            yield "not-json api_key=supersecret123"

    messages: list[tuple[str, tuple[object, ...]]] = []
    monkeypatch.setattr(
        curriculum_planner.logger,
        "warning",
        lambda message, *args: messages.append((message, args)),
    )

    data, raw = asyncio.run(
        curriculum_planner._request_lesson_detail_json(
            _Router(),
            "generate lesson",
            progress=None,
            display_model="test model",
            lesson_id="l1",
            lesson_title="等待项目历史",
            attempt=1,
        )
    )

    assert data is None
    assert "supersecret123" in raw
    logged = repr(messages)
    assert "supersecret123" not in logged
    assert "<redacted:secret>" in logged


def test_lesson_worker_reports_teaching_failure_in_user_language() -> None:
    from debrief.app.workers import LessonDetailWorker

    worker = LessonDetailWorker(None, None, "l1", None)
    values: list[tuple[str, str]] = []
    worker.finished_err.connect(lambda lesson_id, message: values.append((lesson_id, message)))

    worker._on_ok(None)

    assert values == [(
        "l1",
        "模型没有生成完整、可练习的课程内容。当前关卡已保留，可以重新生成。",
    )]


def test_quality_gate_rejects_cached_import_misconceptions() -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["content_md"] += (
        "\n运行后 `sys.path[0]` 输出当前脚本所在目录；"
        "sys.path 的第一个元素是脚本所在目录。"
        "\n把 import 写在函数里时，每次调用函数都会重新导入。"
    )
    spec = LessonSpec(
        id="flow",
        title="应用执行顺序",
        part=4,
        concept_refs=["execution flow"],
        user_code_refs=[CodeRef(file="app.py", lines=[2])],
    )

    issues = lesson_detail_quality_issues(_lesson_detail_from_data(data), spec)

    assert "sys.path[0] 被误说成固定指向脚本目录" in issues
    assert "函数内 import 被误说成每次都会重新执行模块" in issues


def test_quality_gate_requires_real_evidence_for_final_review() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    data = _valid_data()
    data["user_code_refs"] = []
    spec = LessonSpec(
        id="final",
        title="用真实代码完成一次综合复盘",
        part=4,
        concept_refs=["control_flow"],
    )

    issues = lesson_detail_quality_issues(_lesson_detail_from_data(data), spec)

    assert "综合关卡缺少真实项目代码证据" in issues


def test_cached_python_import_claims_are_repaired_deterministically() -> None:
    from debrief.engine.curriculum_planner import (
        LessonDetail,
        _repair_known_python_teaching_errors,
    )

    detail = LessonDetail(
        content_md=(
            "> 运行结果：输出当前脚本所在目录的路径，例如 `/home/user/my_project`\n"
            "> 推导：`sys.path` 是一个列表，第一个元素是脚本所在目录，所以输出该路径。\n"
            "看到 `import xxx`，就知道 Python 会去标准库或当前目录找 `xxx.py`，"
            "把里面的代码执行一遍，然后名字 `xxx` 就能用了。\n"
            "把 `import` 写在函数里面：虽然语法允许，"
            "但每次调用函数都会重新导入，拖慢速度，而且不符合习惯。\n"
            "循环导入：A 导入 B，B 又导入 A，会导致程序卡住或报错。"
        )
    )

    assert _repair_known_python_teaching_errors(detail)
    assert "输出当前脚本所在目录" not in detail.content_md
    assert "每次调用函数都会重新导入" not in detail.content_md
    assert "`sys.modules`" in detail.content_md
    assert "部分初始化状态" in detail.content_md
