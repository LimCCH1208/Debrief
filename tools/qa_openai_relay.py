#!/usr/bin/env python3
"""Loopback-only OpenAI-compatible relay for packaged UI acceptance.

This server is deliberately deterministic and must never be used as a model
substitute in production. It exists so the signed/packaged application can
exercise its real HTTP, SSE, worker, queue, and persistence paths without
spending provider credits or transmitting project code.
"""
from __future__ import annotations

import argparse
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


MODEL_ID = "debrief-qa-learning"
QA_PROVIDER_KEYS = {
    "openai": "sk-debrief-openai-qa",
    "anthropic": "sk-debrief-anthropic-qa",
    "gemini": "sk-debrief-gemini-qa",
    "deepseek": "sk-debrief-deepseek-qa",
}
QA_PROVIDER_MODELS = {
    "openai": "gpt-5-mini",
    "anthropic": "claude-sonnet-4-5",
    "gemini": "gemini-2.5-flash",
    "deepseek": "deepseek-chat",
}
_SYNTHETIC_SOURCE_SECRET = "-".join(
    ("sk", "proj", "debriefsyntheticsource1234567890")
)
_SYNTHETIC_HISTORY_SECRET = "_".join(
    ("ghp", "debriefsynthetichistory1234567890abcdef")
)
DEFAULT_RESPONSE = (
    "这一行先等待 agent 读取项目历史，再把结果交给下一步。"
    "生活里像先拿到快递单，再按单号取包裹；如果读取失败，后面的复盘路线就没有输入。"
    "回到代码看，await 保证 trace 准备好以后才继续调用下一行。"
)
DAILY_SUMMARY_RESPONSE = """- 今天的主线：从项目入口追到课程闯关和代码复盘的完整路线。
- 学会用 `await` 判断等待对象、结果接收位置和恢复执行点。
- 代码证据、运行回执与课程进度已经绑定到同一天的复盘记录。
- 下次继续确认：项目切换后，旧复盘线程是否会被安全隔离。"""
SKELETON_RESPONSE = {
    "lessons": [
        {
            "id": "lesson_01",
            "title": "程序从哪里开始运行",
            "part": 1,
            "prereqs": [],
            "concept_refs": ["entry_point"],
            "user_code_refs": [],
            "estimated_minutes": 5,
        },
        {
            "id": "lesson_02",
            "title": "变量如何保存项目状态",
            "part": 1,
            "prereqs": ["lesson_01"],
            "concept_refs": ["variable"],
            "user_code_refs": [],
            "estimated_minutes": 6,
        },
        {
            "id": "lesson_03",
            "title": "函数如何串起一次任务",
            "part": 2,
            "prereqs": ["lesson_02"],
            "concept_refs": ["function", "call"],
            "user_code_refs": [],
            "estimated_minutes": 7,
        },
        {
            "id": "lesson_04",
            "title": "异步任务为什么需要等待",
            "part": 3,
            "prereqs": ["lesson_03"],
            "concept_refs": ["async", "await"],
            "user_code_refs": [],
            "estimated_minutes": 8,
        },
        {
            "id": "lesson_05",
            "title": "从入口复盘完整执行路线",
            "part": 4,
            "prereqs": ["lesson_04"],
            "concept_refs": ["control_flow"],
            "user_code_refs": [],
            "estimated_minutes": 8,
        },
    ]
}
_LESSON_CONCEPT_REFS = {
    lesson["id"]: list(lesson["concept_refs"])
    for lesson in SKELETON_RESPONSE["lessons"]
}
LESSON_RESPONSE = {
    "content_md": """## 0. 从这里开始
这是第一课，我们从最基础的地方开始：先弄清楚一个程序究竟从哪里开始、电脑接下来会做什么。后面的变量、函数和异步任务都要建立在这个顺序感上，所以这一关先把整条学习路线的地基搭稳。

## 1. 你将学会
学完这节，你能面对一个陌生项目，先找到程序入口，再用自己的话说明电脑会怎样按顺序执行指令。比如看到一个启动文件时，你能判断哪一步先发生、哪一步后发生，而不是把整份代码当成同时运行的一团文字。

## 2. 它是什么 (用类比复盘)
把程序想成剧院正式开场前的一份舞台执行单。观众入场后，舞台监督先确认开场信号，接着灯光、音乐和演员按照执行单上的顺序依次行动，最后观众才看到一场完整演出。如果没有明确的开场信号，所有人都知道自己的工作，却不知道什么时候开始；如果跳过顺序，灯还没亮演员就登场，结果也会混乱。

- 舞台监督收到的开场信号 → 程序找到入口
- 执行单上一项接一项的动作 → 代码按顺序执行指令
- 舞台上最终出现的画面 → 程序运行后产生的结果

这组映射还有一个关键关系：入口 → 第一条动作 → 下一条动作 → 最终结果。类比只帮助建立直觉，真正执行规则是：程序从约定的入口开始，在没有分支或循环改变路线时，按照代码写下的先后顺序向下执行。

## 3. 用法逐步拆
先把“程序”理解成人写给电脑的一组明确指令。电脑不会猜作者心里想什么，也不会自动把最后一行提前完成；它只会从入口接过控制权，再依次处理当前路线上的步骤。阅读陌生项目时，可以把自己当成电脑，用手指沿着执行路线移动，每次只回答三个问题：我从哪里开始、我现在执行哪一步、下一步去哪里。

例子 1：一个只有“启动应用”这一条指令的小程序。电脑先找到入口，再执行唯一的启动动作，所以执行后，应用进入已启动状态。你可以这样判断：先圈出入口，再看入口后紧跟的第一条指令，因为没有别的路线，所以这条指令就是当前结果。

例子 2：执行单依次写着“读取设置”和“显示首页”。电脑先从入口进入，再读取设置，然后才显示首页，所以执行后，首页使用的是已经读到的设置。你可以这样判断：先给两步标上 1 和 2，再检查第二步是否依赖第一步，因为显示首页需要设置，所以不能把顺序倒过来。

例子 3：执行单写着“检查项目”“建立课程地图”“打开第一关”。电脑先检查项目，再根据检查结果建立地图，然后才打开地图上的第一关，所以执行后，用户看到的是与当前项目对应的课程入口。你可以这样判断：先找每一步产生的结果，再看下一步使用了哪个结果，因为后一项需要前一项的产物，所以沿依赖关系就能还原执行路线。

三个例子分别只有一步、两步和三步，但判断方法没有变化：入口确定起点，顺序确定过程，最后一项给出当前可见结果。遇到真实代码时，不需要一次看懂所有细节；先把关键行改写成动作短句，再按编号串起来。只要能稳定回答“现在轮到谁”，后面学习变量保存了什么、函数封装了什么，就有了可以落脚的位置。

## 4. 把这条判断带回你的项目
回到自己的项目时，先不要急着读完整文件。先找启动命令或入口文件，再把入口后的动作编号成第一步、第二步、第三步；每走一步都写下它产生了什么结果，以及下一步是否使用了这个结果。当前关卡还不要求你认出所有语法，只要求你能用“入口、顺序、结果”把主干讲清楚。后续关卡会再把这些动作逐一绑定到真实文件和行号。

## 5. 容易踩的坑
第一，不要把文件最上面出现的每一行都当成业务入口，有些行只是在准备工具。第二，不要认为所有代码同时执行，普通路线仍然有先后。第三，不要只背入口文件名；真正要掌握的是“从起点沿执行关系追踪结果”的方法，这样换一个项目仍然会判断。

## 6. 关键点总结
- 入口决定从哪里开始
- 指令通常按顺序执行
- 后一步可以依赖前一步
- 沿结果追踪执行路线
- 先看主干，再补细节
""",
    "user_code_refs": [],
    "exercises": [
        {
            "type": "describe_state",
            "checkpoint_role": "understanding",
            "concept_refs": _LESSON_CONCEPT_REFS["lesson_01"],
            "intro": "请用这一课的三个关键词补全判断：程序会从哪里开始，又会怎样处理后面的指令？",
            "code": "",
            "expected_output": "程序会从入口开始，按顺序执行指令",
            "hint": "回看关键点总结里的前两条，不需要写代码。",
            "explanation": "先找到入口，才能确定第一步；再沿代码顺序向下追踪，所以完整判断是程序从入口开始并按顺序执行指令。容易出错的地方是只说“程序会运行”，却没有交代起点和顺序。",
        },
        {
            "type": "predict_output",
            "checkpoint_role": "transfer",
            "concept_refs": _LESSON_CONCEPT_REFS["lesson_01"],
            "intro": "换到机场登机的新场景，下面两步按什么顺序出现在标准输出里？",
            "code": "print('核验登机牌')\nprint('允许登机')",
            "options": [],
            "expected_output": "核验登机牌\n允许登机",
            "hint": "代码从上到下执行，每次 print 单独输出一行。",
            "explanation": "第一行先输出核验登机牌，第二行再输出允许登机，所以标准输出保持相同顺序。常见错误是跳过第一行，或把两次输出写到同一行。",
        },
    ],
}


_LESSON_BLUEPRINTS = {
    "lesson_02": {
        "title": "变量如何保存项目状态",
        "previous": "上一关我们先找到了程序入口，也确认了普通指令会按顺序向下执行",
        "ability": "看到一次赋值时，指出哪个名字保存了什么值，并判断再次赋值后旧值去了哪里",
        "scenario": "片场的道具寄存柜",
        "actor": "贴着名字的柜门",
        "code_object": "变量名",
        "action": "工作人员把新道具放进指定柜子",
        "code_action": "赋值把右侧的值交给左侧变量",
        "result": "再次打开柜门时只看到最后放进去的道具",
        "code_result": "读取变量时得到它当前保存的值",
        "rule": "赋值先计算右侧的值，再把它保存到左侧变量；同一个变量再次赋值时，当前值会被新的值替换",
        "examples": [
            ("status = ready", "status 现在装的是 ready", "找等号左侧的名字", "读取右侧交过去的值"),
            ("status 先保存 ready，随后又保存 running", "status 现在装的是 running", "按时间顺序看两次赋值", "保留最后一次交给它的值"),
            ("source 保存 ready，target 再保存 source 当前的值", "source 和 target 此时都保存 ready", "先确定 source 当前是什么", "把这个值交给 target"),
        ],
        "project": "课程生成时会把项目路径、所选模型和当前关卡分别保存在状态变量里，界面读取这些变量后才能恢复同一条学习路线。",
        "pitfall": "不要把变量名当成值本身，也不要以为第一次赋值会永远保留。再次赋值后要沿执行顺序重新判断当前值；读取另一个变量时，还要看读取发生的那个时刻它保存了什么。",
        "summary": ["变量名指向当前值", "赋值先看右侧", "再次赋值会覆盖", "按执行时刻判断"],
        "answer": "status 现在装的是 running",
        "question": "换到界面主题的新场景：theme 先保存 light，随后又保存 dark。最后读取 theme 会得到什么？",
        "options": ["A. light", "B. dark", "C. 两个值同时出现", "D. 什么都没有"],
        "correct": "B",
        "explanation": "先按执行顺序看第一次赋值，再看第二次赋值覆盖了当前值，所以最后读取到 dark。常见错误是停在第一次赋值，没有继续沿路线往下看。",
    },
    "lesson_03": {
        "title": "函数如何串起一次任务",
        "previous": "上一关我们学会了用变量保存某一步产生的状态",
        "ability": "看到一个函数定义和调用时，分清“把步骤命名”和“真正执行步骤”，再说出返回结果交给了谁",
        "scenario": "制作团队反复使用的标准流程卡",
        "actor": "流程卡上醒目的名称",
        "code_object": "函数名",
        "action": "工作人员按名称取出流程卡并照着执行",
        "code_action": "调用函数时运行函数内部的步骤",
        "result": "流程完成后把成品或结果交回下一位工作人员",
        "code_result": "return 把结果交回调用位置",
        "rule": "定义函数只是把一组步骤收在一个名字下面；写出函数调用时才执行这些步骤，return 给出的结果会回到调用位置",
        "examples": [
            ("先定义 prepare，再调用 prepare", "执行后，准备步骤运行一次", "先区分定义和调用", "看到括号时确认这次开始执行"),
            ("result 接住 prepare 调用返回的结果", "执行后，result 保存 prepare 交回的值", "先进入函数完成步骤", "再沿 return 回到等号左侧"),
            ("先调用 prepare，再调用 publish", "执行后，准备和发布按这个顺序各执行一次", "先给两个调用编号", "再沿调用顺序还原完整任务"),
        ],
        "project": "项目导入、课程生成和课程显示分别由不同函数负责；控制器按顺序调用它们，并把前一步返回的项目编号交给下一步继续使用。",
        "pitfall": "不要看到函数定义就认为任务已经运行，也不要忽略 return 的结果去了哪里。调用同一个函数两次会执行两次；如果调用顺序改变，依赖前一步结果的后续动作也会改变。",
        "summary": ["定义给步骤命名", "调用才真正执行", "return 交回结果", "调用顺序串起任务"],
        "answer": "函数把一组步骤收在一个名字下面，调用时才执行",
        "question": "换到导出报告的新场景：代码定义了 export_report，但还没有写 export_report()。此时哪句话准确？",
        "options": ["A. 报告已经导出", "B. 只给导出步骤命了名，还没有执行", "C. 函数名已经被删除", "D. 程序会自动调用它"],
        "correct": "B",
        "explanation": "定义只把导出步骤收在 export_report 名字下，出现 export_report() 调用时才执行，所以 B 准确。常见错误是把看到定义和实际运行混成一件事。",
    },
    "lesson_04": {
        "title": "异步任务为什么需要等待",
        "previous": "上一关我们用函数把多个步骤接成了一次完整任务",
        "ability": "看到 await 时指出程序正在等谁、结果回来后保存到哪里，以及下一步从哪里继续",
        "scenario": "餐厅前台把订单交给厨房后等待出餐",
        "actor": "前台手里的订单号码",
        "code_object": "正在等待的任务",
        "action": "厨房独立处理订单，前台等待完成通知",
        "code_action": "await 暂停当前任务直到结果可用",
        "result": "菜品完成后回到前台，再交给对应顾客",
        "code_result": "返回值交给左侧变量，当前任务从下一步继续",
        "rule": "await 只暂停当前异步任务，等待右侧任务给出结果；结果到达后先交给接收位置，再从 await 后面的步骤继续",
        "examples": [
            ("trace 等待 read_history 完成", "执行后，trace 保存读取到的历史结果", "先找 await 右侧的任务", "再看等号左侧谁接结果"),
            ("先创建读取任务，稍后再 await 它", "执行后，程序在 await 处取得结果并继续", "先区分创建和等待", "再定位真正暂停的位置"),
            ("先等待历史，再用历史生成课程", "执行后，生成课程时历史已经准备好", "先画出前后依赖", "再确认后一步只在结果到达后发生"),
        ],
        "project": "项目复盘先异步读取 Agent 历史，再把读取结果交给课程规划器。等待关系保证课程生成时不会拿到尚未准备好的空输入。",
        "pitfall": "不要把 await 理解成让整个应用停止，也不要把创建任务误当成结果已经回来。判断时始终找三个位置：等待对象、接收结果的位置、恢复执行的下一步。",
        "summary": ["await 等待结果", "只暂停当前任务", "结果交给接收位置", "完成后继续下一步"],
        "answer": "await 会等待任务结果，再从下一步继续",
        "question": "换到加载头像的新场景：avatar = await load_avatar() 完成后，程序最先发生什么？",
        "options": ["A. 永远停在 await", "B. 丢弃头像结果", "C. 把结果交给 avatar 再继续", "D. 跳回程序入口"],
        "correct": "C",
        "explanation": "先等待 load_avatar 完成，再把返回结果交给 avatar，所以随后才能继续下一步。常见错误是认为 await 会永久停止整个应用。",
    },
    "lesson_05": {
        "title": "从入口复盘完整执行路线",
        "previous": "前四关已经分别确认了入口、状态、函数调用和异步等待",
        "ability": "把陌生项目压缩成一条可验证主干，从入口出发，沿状态和依赖关系复述最终结果",
        "scenario": "城市轨道控制中心查看一列车的完整行驶路线",
        "actor": "线路图上的始发站",
        "code_object": "程序入口",
        "action": "列车按站点和换乘关系向前行驶",
        "code_action": "函数调用、状态变化和等待关系决定后续步骤",
        "result": "控制中心能解释列车为何到达当前终点",
        "code_result": "复盘者能用证据还原产品结果是怎样产生的",
        "rule": "完整复盘先确定入口，再逐步记录每个动作产生的状态和后续依赖；遇到调用就进入对应步骤，遇到 await 就等结果，最后把主干结果与界面行为对上",
        "examples": [
            ("入口启动项目扫描", "执行后，项目文件被整理成可用证据", "先固定唯一入口", "再记录第一步产物"),
            ("扫描结果交给课程生成函数", "执行后，课程地图使用当前项目证据生成", "先看函数接收什么", "再看返回结果交给哪里"),
            ("课程完成状态写回数据库并刷新界面", "执行后，XP、归档状态和下一关同时使用同一份记录", "先沿数据库写入确认事实", "再对照界面是否展示同一结果"),
        ],
        "project": "debrief 的主线正是项目发现、导入证据、生成课程、完成练习、写回学习状态。把五个节点串起来，就能解释用户从 Agent 卡片到课程完成的全过程。",
        "pitfall": "不要一开始钻进所有文件，也不要只凭界面猜后台已经完成。先保留主干，再为每个关键结果找数据库、缓存或日志证据；只有前后状态一致，复盘路线才算闭合。",
        "summary": ["入口固定起点", "状态记录变化", "依赖决定后续", "证据闭合整条路线"],
        "answer": "入口确定起点，依赖关系确定后续路线",
        "question": "换到设备巡检系统的新场景：要解释告警通知怎样产生，哪种顺序最可靠？",
        "options": ["A. 先背所有文件名", "B. 只看通知界面", "C. 随机打开代码", "D. 从巡检入口沿检测状态和通知依赖找证据"],
        "correct": "D",
        "explanation": "先确定巡检入口，再沿检测状态和通知依赖收集证据，所以 D 能形成可复现路线。其他做法都缺少从原因到结果的连续关系。",
    },
}


def _build_lesson_response(lesson_id: str) -> dict[str, Any]:
    blueprint = _LESSON_BLUEPRINTS[lesson_id]
    example_rows = []
    for index, (setup, result, first, second) in enumerate(
        blueprint["examples"], start=1
    ):
        result = result.removeprefix("执行后，").removeprefix("执行后,")
        first = first.removeprefix("先")
        second = second.removeprefix("再")
        example_rows.append(
            f"例子 {index}：{setup}。执行后，{result}。你可以这样判断："
            f"先{first}，再{second}，所以能得到这个结果。"
        )
    examples = "\n\n".join(example_rows)
    project_section = (
        "\n\n## 4. 把这条判断带回你的项目\n"
        "回到自己的项目时，先寻找能观察到这条规则的入口或结果，再用本关的判断方法解释它。"
        "这一关只教查找与验证方法，不编造文件或行号；后面的项目关卡会把判断落到真实代码证据。"
        if lesson_id == "lesson_02"
        else "\n\n## 4. 你的项目里在哪用了\n" + blueprint["project"]
    )
    summary = "\n".join(f"- {item}" for item in blueprint["summary"])
    opening_title = "从这里开始" if lesson_id == "lesson_01" else "接上一课"
    opening_body = (
        "这是第一课，我们先说明为什么课程从这里开始，并给后续路线打下基础"
        if lesson_id == "lesson_01"
        else (
            f"{blueprint['previous']}。这一课在它的基础上学习"
            f"“{blueprint['title']}”，把上一关留下的结果继续接到下一步"
        )
    )
    content = f"""## 0. {opening_title}
{opening_body}。

## 1. 你将学会
学完这节，你能{blueprint['ability']}。比如重新打开一段陌生代码时，你不需要猜作者意图，而是能沿已经学过的证据位置独立判断当前状态和下一步。

## 2. 它是什么 (用类比复盘)
把这一课想成{blueprint['scenario']}。先确认负责起点的角色，接着完成对应动作，最后检查交接出来的结果；如果漏掉其中一步，后面的人就无法知道该使用哪份信息。这个过程不是装饰性的比喻，而是帮助我们先看到动作与结果的连续关系。

- {blueprint['actor']} → {blueprint['code_object']}
- {blueprint['action']} → {blueprint['code_action']}
- {blueprint['result']} → {blueprint['code_result']}

类比只帮助建立直觉，真正执行规则是：{blueprint['rule']}。

## 3. 用法逐步拆
先不要一次读完整个项目。把当前关卡压缩成“起点、动作、结果”三格，每完成一格再检查下一格使用了什么。这样做的目的不是背术语，而是形成一套下次换项目仍能复用的判断方法。每个例子只比前一个多一个变化，先验证最小关系，再增加交接，最后还原一条小路线。

{examples}

三个例子分别验证单步状态、两步交接和完整小路线。面对真实项目时，也先把长代码改写成动作短句，再给动作编号，最后为每个结果找一个可以回看的证据。只要能稳定回答“现在轮到哪一步、这一步拿到了什么、下一步为什么能开始”，就不是在背答案，而是在建立可迁移的复盘能力。{project_section}

## 5. 容易踩的坑
{blueprint['pitfall']}

## 6. 关键点总结
{summary}
"""
    return {
        "content_md": content,
        "user_code_refs": [],
        "exercises": [
            {
                "type": "describe_state",
                "checkpoint_role": "understanding",
                "concept_refs": _LESSON_CONCEPT_REFS[lesson_id],
                "intro": f"请用一句话复述这一关的核心判断：{blueprint['title']}。",
                "code": "",
                "expected_output": blueprint["answer"],
                "hint": "回看关键点总结，并按起点、动作、结果的顺序组织答案。",
                "explanation": (
                    "先找这一关的起点，再判断动作改变了什么，所以能得到标准答案。"
                    "常见错误是只复述名词，没有说明动作和结果之间的关系。"
                ),
            },
            {
                "type": "mcq",
                "checkpoint_role": "transfer",
                "concept_refs": _LESSON_CONCEPT_REFS[lesson_id],
                "intro": blueprint["question"],
                "code": "",
                "options": blueprint["options"],
                "expected_output": blueprint["correct"],
                "hint": "先排除没有沿执行顺序或依赖关系判断的选项。",
                "explanation": blueprint["explanation"],
            },
        ],
    }


LESSON_RESPONSES = {
    "lesson_01": LESSON_RESPONSE,
    **{
        lesson_id: _build_lesson_response(lesson_id)
        for lesson_id in _LESSON_BLUEPRINTS
    },
}


def _lesson_response_for_prompt(prompt: str, lesson_id: str) -> dict[str, Any]:
    title_match = re.search(r"- 标题:\s*([^\n]+)", prompt)
    title = title_match.group(1).strip() if title_match else ""
    concept_match = re.search(
        r"- (?:本课要新教的概念|本关新概念):\s*([^\n]+)",
        prompt,
    )
    concepts = [
        value.strip()
        for value in re.split(r"[,，]", concept_match.group(1))
        if value.strip() and not value.strip().startswith("(")
    ] if concept_match else []

    source_id = lesson_id
    if title and title != str(_LESSON_BLUEPRINTS.get(lesson_id, {}).get("title") or ""):
        lowered = title.casefold()
        if any(marker in lowered for marker in ("entry", "入口", "开始运行")):
            source_id = "lesson_01"
        elif any(marker in lowered for marker in ("variable", "state", "变量", "状态")):
            source_id = "lesson_02"
        elif any(marker in lowered for marker in ("function", "call", "函数", "调用", "main")):
            source_id = "lesson_03"
        elif any(marker in lowered for marker in ("async", "await", "异步", "等待")):
            source_id = "lesson_04"
        else:
            source_id = "lesson_05"

    response = json.loads(json.dumps(LESSON_RESPONSES[source_id], ensure_ascii=False))
    language_match = re.search(
        r"(?:课程语言|本项目主语言|项目主语言|语言):\s*"
        r"(JavaScript|TypeScript)",
        prompt,
    )
    if language_match:
        for exercise in response.get("exercises", []):
            if exercise.get("type") != "predict_output":
                continue
            code = str(exercise.get("code") or "")
            if code:
                exercise["code"] = re.sub(
                    r"(?m)^print\((.+)\)$",
                    r"console.log(\1);",
                    code,
                )
                exercise["hint"] = str(exercise.get("hint") or "").replace(
                    "print",
                    "console.log",
                )
                exercise["explanation"] = str(
                    exercise.get("explanation") or ""
                ).replace("print", "console.log")
    if concepts:
        for exercise in response.get("exercises", []):
            exercise["concept_refs"] = list(concepts)
    return response


def _message_text(payload: dict[str, Any]) -> str:
    messages = payload.get("messages")
    if not isinstance(messages, list):
        return ""
    parts: list[str] = []
    for message in messages:
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        if isinstance(content, str):
            parts.append(content)
        elif isinstance(content, list):
            parts.extend(
                str(item.get("text") or "")
                for item in content
                if isinstance(item, dict) and item.get("type") == "text"
            )
    return "\n".join(part for part in parts if part)


def _grade_response(prompt: str) -> str:
    expected_match = re.search(r"预期答案:\s*`([^`]*)`", prompt)
    answer_match = re.search(
        r"【用户答案】\s*(.*?)\s*【练习校准铁律】",
        prompt,
        flags=re.DOTALL,
    )
    expected = expected_match.group(1).strip() if expected_match else ""
    answer = answer_match.group(1).strip() if answer_match else ""
    normalized_expected = expected.casefold().rstrip("。.!！")
    normalized_answer = answer.casefold().rstrip("。.!！")
    correct = bool(normalized_expected and normalized_answer == normalized_expected)
    if (
        not correct
        and "await" in normalized_expected
        and "await" in normalized_answer
    ):
        correct = all(
            marker in normalized_answer
            for marker in ("结果", "继续")
        ) and any(marker in normalized_answer for marker in ("等", "等待"))
    payload = {
        "grade": "correct" if correct else "wrong",
        "feedback": (
            "判断和预期证据一致，可以继续下一项。"
            if correct
            else "先找题目要求的起点，再沿执行顺序检查后一步依赖了什么。"
        ),
    }
    return json.dumps(payload, ensure_ascii=False)


def _retry_response(prompt: str) -> str:
    type_match = re.search(r'type = "([a-z_]+)"', prompt)
    exercise_type = type_match.group(1) if type_match else "predict_output"
    concept_match = re.search(
        r"【本次修复题必须继续验证的本关概念 token】\s*\n([^\n]+)",
        prompt,
    )
    concept_refs = [
        value.strip()
        for value in re.split(r"[,，]", concept_match.group(1))
        if value.strip() and not value.strip().startswith("(")
    ] if concept_match else []
    fixtures = {
        "mcq": {
            "type": "mcq",
            "intro": "换一个执行场景，只看哪一步必须先完成。下面哪个判断最准确？",
            "code": "入口 -> 检查项目 -> 建立课程地图",
            "options": [
                "A. 课程地图可以先于项目检查完成",
                "B. 先检查项目，再用检查结果建立课程地图",
                "C. 两步一定同时发生",
                "D. 执行顺序不会影响结果",
            ],
            "expected_output": "B",
            "hint": "先找后一步需要使用哪一步的结果。",
            "explanation": (
                "先完成项目检查，才能得到建立课程地图所需的信息；"
                "再使用检查结果生成地图，所以 B 对应完整的依赖顺序。"
            ),
        },
        "describe_state": {
            "type": "describe_state",
            "intro": "换一个场景，只说明入口之后的执行顺序和最终结果。",
            "code": "入口 -> 读取设置 -> 显示首页",
            "options": [],
            "expected_output": "先读取设置，再用设置显示首页",
            "hint": "先看显示首页依赖哪一步准备的数据。",
            "explanation": (
                "先读取设置，程序才拿到首页需要的数据；再显示首页，"
                "所以最终画面使用的是已经准备好的设置。"
            ),
        },
        "cloze": {
            "type": "cloze",
            "intro": "想让首页使用已经读取的设置，只需要补上中间动作。",
            "code": "入口 -> ___ -> 显示首页",
            "options": [],
            "expected_output": "读取设置",
            "hint": "先找显示首页前必须准备的数据。",
            "explanation": (
                "先读取设置，才能准备首页使用的数据；再显示首页，"
                "所以空位应当是读取设置这一步。"
            ),
        },
        "predict_output": {
            "type": "predict_output",
            "intro": "换一个最小例子，只观察这条指令产生的结果。",
            "code": "print('ready')",
            "options": [],
            "expected_output": "ready",
            "hint": "先看 print 括号里交给输出的文字。",
            "explanation": (
                "先读取 print 括号里的字符串 ready，再把它输出到屏幕；"
                "所以最终结果是 ready。"
            ),
        },
    }
    response = dict(fixtures.get(exercise_type, fixtures["predict_output"]))
    language_match = re.search(
        r"(?:课程语言|本项目主语言|项目主语言|语言):\s*"
        r"(JavaScript|TypeScript)",
        prompt,
    )
    node_language = language_match.group(1) if language_match else ""
    if node_language and exercise_type == "predict_output":
        response.update({
            "code": "console.log('ready');",
            "hint": "先看 console.log 括号里交给输出的文字。",
            "explanation": (
                "先读取 console.log 括号里的字符串 ready，再把它输出到屏幕；"
                "所以最终结果是 ready。"
            ),
        })
    response["concept_refs"] = concept_refs[:1] or ["entry_point"]
    concept = response["concept_refs"][0]
    concept_key = re.sub(r"[\s_-]+", "", concept.casefold())
    if concept_key in {"async", "await", "异步任务"}:
        response.update({
                "intro": "只看 await 这一行：任务完成后，status 会保存什么状态？",
                "code": (
                    "async function loadStatus() {\n"
                    "  return 'ready';\n"
                    "}\n"
                    "async function main() {\n"
                    "  const status = await loadStatus();\n"
                    "}\n"
                    "main();"
                    if node_language
                    else (
                        "async def load_status(): return 'ready'\n"
                        "async def main(): return await load_status()"
                    )
                ),
                "expected_output": "调用 main 后，load_status 完成并返回 ready",
                "hint": "先看 await 右侧任务返回什么，再看 main 会返回什么。",
                "explanation": (
                    "先运行 async 定义的 load_status 任务，再由 await 等到 ready；"
                    "然后 main 返回这个结果，所以当前任务可以带着 ready 继续。"
                ),
            })
    if exercise_type == "predict_output" and concept_key == "entrypoint":
        response.update(
            {
                "intro": "只观察 main 这个程序入口被调用后输出的文字。",
                "code": (
                    "function main() {\n  console.log('ready');\n}\nmain();"
                    if node_language
                    else "def main():\n    print('ready')\nmain()"
                ),
                "expected_output": "ready",
                "hint": (
                    "先找到 main() 这次入口调用，再进入函数体。"
                ),
                "explanation": (
                    "先执行 main() 这次入口调用，再进入 main 函数运行输出语句；"
                    "所以标准输出是 ready，不能跳过入口直接猜结果。"
                ),
            }
        )
    visible = " ".join(
        str(response.get(key) or "")
        for key in ("intro", "code", "explanation")
    ).replace("_", "").replace("-", "").replace(" ", "").casefold()
    signal = concept.replace("_", "").replace("-", "").replace(" ", "").casefold()
    if signal and signal not in visible:
        response["intro"] = f"{response['intro']} 本题继续验证 {concept}。"
    return json.dumps(response, ensure_ascii=False)


def _anchor_replay_response(prompt: str) -> str:
    line_match = re.search(r"用户刚点击「复盘第 (\d+) 行」", prompt)
    line = line_match.group(1) if line_match else "1"
    selected_match = re.search(r"- 选中行内容: `([^`\n]*)`", prompt)
    selected = selected_match.group(1).strip() if selected_match else ""
    definition_match = re.search(
        r"\b(async\s+def|def|class)\s+([A-Za-z_][A-Za-z0-9_]*)",
        selected,
    )
    if definition_match:
        symbol = f"{definition_match.group(1)} {definition_match.group(2)}"
    else:
        keyword = next(
            (
                candidate
                for candidate in (
                    "await", "return", "def", "class", "if", "for", "while", "import"
                )
                if re.search(rf"\b{candidate}\b", selected)
            ),
            None,
        )
        symbol_match = re.search(r"[A-Za-z_][A-Za-z0-9_]*", selected)
        symbol = keyword or (symbol_match.group(0) if symbol_match else "async def")
    return (
        "💡 你这段代码让当前项目沿真实证据继续执行。\n\n"
        f"🎯 你在第 {line} 行用了 {symbol}——"
        "先确认这一行产生的结果，再看下一步怎样使用它。\n\n"
        "💭 想一下: 如果跳过这一行, 你猜下一步会拿到什么?"
    )


def _response_for_payload(payload: dict[str, Any]) -> str:
    prompt = _message_text(payload)
    if "今天持久化下来的代码对话、课程练习和学习事件" in prompt:
        return DAILY_SUMMARY_RESPONSE
    if "用户刚点击「复盘第" in prompt and "先看一眼锚点" in prompt:
        return _anchor_replay_response(prompt)
    if "debrief 练习校准伙伴" in prompt:
        return _grade_response(prompt)
    if "同一个知识目标" in prompt or "【低挫败支持档位" in prompt:
        return _retry_response(prompt)
    if (
        "debrief 复盘路线规划器" in prompt
        or ("课程地图" in prompt and "lessons" in prompt)
    ):
        return json.dumps(SKELETON_RESPONSE, ensure_ascii=False)
    if "debrief 复盘伙伴" in prompt or (
        "content_md" in prompt and "exercises" in prompt
    ):
        match = re.search(r"- id: (lesson_0[1-5])", prompt)
        lesson_id = match.group(1) if match else "lesson_01"
        return json.dumps(
            _lesson_response_for_prompt(prompt, lesson_id),
            ensure_ascii=False,
        )
    return DEFAULT_RESPONSE


def _completion_chunks(content: str) -> list[str]:
    width = max(1, len(content) // 3)
    return [content[index:index + width] for index in range(0, len(content), width)]


def _sse_body(content: str) -> bytes:
    rows: list[str] = []
    for chunk in _completion_chunks(content):
        payload = {
            "id": "chatcmpl-debrief-qa",
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": MODEL_ID,
            "choices": [
                {
                    "index": 0,
                    "delta": {"content": chunk},
                    "finish_reason": None,
                }
            ],
        }
        rows.append(f"data: {json.dumps(payload, ensure_ascii=False)}\n\n")
    stop = {
        "id": "chatcmpl-debrief-qa",
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": MODEL_ID,
        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
    }
    rows.append(f"data: {json.dumps(stop, ensure_ascii=False)}\n\n")
    rows.append("data: [DONE]\n\n")
    return "".join(rows).encode("utf-8")


def _native_prompt_payload(provider_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Translate native QA requests into the relay's deterministic prompt shape."""
    messages: list[dict[str, Any]] = []
    if provider_id == "anthropic":
        system = payload.get("system")
        if system:
            messages.append({"role": "system", "content": system})
        raw_messages = payload.get("messages")
        if isinstance(raw_messages, list):
            messages.extend(
                message for message in raw_messages if isinstance(message, dict)
            )
    elif provider_id == "gemini":
        system = payload.get("systemInstruction")
        if isinstance(system, dict):
            parts = system.get("parts")
            if isinstance(parts, list):
                messages.append({"role": "system", "content": parts})
        contents = payload.get("contents")
        if isinstance(contents, list):
            for content in contents:
                if not isinstance(content, dict):
                    continue
                raw_parts = content.get("parts")
                text_parts = (
                    [
                        {"type": "text", "text": str(part.get("text") or "")}
                        for part in raw_parts
                        if isinstance(part, dict) and part.get("text")
                    ]
                    if isinstance(raw_parts, list)
                    else []
                )
                messages.append({
                    "role": str(content.get("role") or "user"),
                    "content": text_parts,
                })
    return {"messages": messages}


def _anthropic_sse_body(content: str, model: str) -> bytes:
    rows = [
        (
            "event: message_start\n"
            "data: "
            + json.dumps(
                {
                    "type": "message_start",
                    "message": {
                        "id": "msg_debrief_qa",
                        "type": "message",
                        "role": "assistant",
                        "content": [],
                        "model": model,
                        "stop_reason": None,
                        "stop_sequence": None,
                        "usage": {"input_tokens": 8, "output_tokens": 0},
                    },
                },
                ensure_ascii=False,
            )
            + "\n\n"
        ),
        (
            "event: content_block_start\n"
            "data: "
            + json.dumps(
                {
                    "type": "content_block_start",
                    "index": 0,
                    "content_block": {"type": "text", "text": ""},
                },
                ensure_ascii=False,
            )
            + "\n\n"
        ),
    ]
    for chunk in _completion_chunks(content):
        rows.append(
            "event: content_block_delta\n"
            "data: "
            + json.dumps(
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": chunk},
                },
                ensure_ascii=False,
            )
            + "\n\n"
        )
    rows.extend([
        (
            "event: content_block_stop\n"
            'data: {"type":"content_block_stop","index":0}\n\n'
        ),
        (
            "event: message_delta\n"
            "data: "
            + json.dumps(
                {
                    "type": "message_delta",
                    "delta": {
                        "stop_reason": "end_turn",
                        "stop_sequence": None,
                    },
                    "usage": {"output_tokens": max(1, len(content) // 4)},
                },
                ensure_ascii=False,
            )
            + "\n\n"
        ),
        'event: message_stop\ndata: {"type":"message_stop"}\n\n',
    ])
    return "".join(rows).encode("utf-8")


def _gemini_sse_body(content: str, model: str) -> bytes:
    rows: list[str] = []
    chunks = _completion_chunks(content)
    for index, chunk in enumerate(chunks):
        candidate: dict[str, Any] = {
            "content": {
                "parts": [{"text": chunk}],
                "role": "model",
            },
            "index": 0,
        }
        if index == len(chunks) - 1:
            candidate["finishReason"] = "STOP"
        rows.append(
            "data: "
            + json.dumps(
                {
                    "candidates": [candidate],
                    "usageMetadata": {
                        "promptTokenCount": 8,
                        "candidatesTokenCount": max(1, len(content) // 4),
                        "totalTokenCount": max(9, len(content) // 4 + 8),
                    },
                    "modelVersion": model,
                },
                ensure_ascii=False,
            )
            + "\n\n"
        )
    return "".join(rows).encode("utf-8")


class _RequestLog:
    def __init__(self, path: Path | None):
        self._path = path
        self._lock = threading.Lock()

    def append(self, payload: dict[str, Any]) -> None:
        if self._path is None:
            return
        row = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(row + "\n")


class QAOpenAIHandler(BaseHTTPRequestHandler):
    server_version = "debrief-qa-relay/1"

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        expected = getattr(self.server, "expected_key", "")
        return not expected or self.headers.get("Authorization") == f"Bearer {expected}"

    def _catalog_provider(self) -> tuple[str, str] | None:
        expected = getattr(self.server, "expected_key", "")
        authorization = self.headers.get("Authorization")
        if not expected or authorization == f"Bearer {expected}":
            return ("relay", "bearer")
        if authorization == f"Bearer {QA_PROVIDER_KEYS['openai']}":
            return ("openai", "bearer")
        if authorization == f"Bearer {QA_PROVIDER_KEYS['deepseek']}":
            return ("deepseek", "bearer")
        if (
            self.headers.get("x-api-key") == QA_PROVIDER_KEYS["anthropic"]
            and self.headers.get("anthropic-version") == "2023-06-01"
        ):
            return ("anthropic", "x-api-key")
        if self.headers.get("x-goog-api-key") == QA_PROVIDER_KEYS["gemini"]:
            return ("gemini", "x-goog-api-key")
        return None

    def _read_json_payload(self) -> dict[str, Any] | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            self._send_json(400, {"error": {"message": "invalid JSON"}})
            return None
        if not isinstance(payload, dict):
            self._send_json(400, {"error": {"message": "invalid JSON"}})
            return None
        return payload

    def _send_native_stream(
        self,
        *,
        provider_id: str,
        path: str,
        payload: dict[str, Any],
    ) -> None:
        expected_key = QA_PROVIDER_KEYS[provider_id]
        supplied_key = (
            self.headers.get("x-api-key")
            if provider_id == "anthropic"
            else self.headers.get("x-goog-api-key")
        )
        if supplied_key != expected_key:
            self._send_json(401, {"error": {"message": "invalid QA credential"}})
            return
        normalized = _native_prompt_payload(provider_id, payload)
        response = _response_for_payload(normalized)
        model = str(payload.get("model") or QA_PROVIDER_MODELS[provider_id])
        if provider_id == "gemini":
            model_match = re.search(r"/models/([^:]+):", path)
            if model_match:
                model = model_match.group(1)
            body = _gemini_sse_body(response, model)
        else:
            body = _anthropic_sse_body(response, model)
        self.server.request_log.append(
            {
                "method": "POST",
                "path": path,
                "catalog_provider": provider_id,
                "native_generation": True,
                "model": model,
                "stream": True,
                "message_count": len(normalized["messages"]),
                "status": 200,
            }
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - stdlib HTTP hook
        path = urlsplit(self.path).path
        if path != "/v1/models":
            self._send_json(404, {"error": {"message": "not found"}})
            return
        catalog_route = self._catalog_provider()
        if catalog_route is None:
            self._send_json(401, {"error": {"message": "invalid QA credential"}})
            return
        provider_id, auth_scheme = catalog_route
        catalog_failure_lock = getattr(
            self.server,
            "catalog_failure_lock",
            None,
        )
        should_fail_catalog = False
        if catalog_failure_lock is not None:
            with catalog_failure_lock:
                remaining = int(
                    getattr(self.server, "catalog_failures_remaining", 0)
                )
                if remaining > 0:
                    self.server.catalog_failures_remaining = remaining - 1
                    should_fail_catalog = True
        if should_fail_catalog:
            self.server.request_log.append(
                {
                    "method": "GET",
                    "path": path,
                    "status": 503,
                    "failure_mode": "catalog_transient",
                }
            )
            self._send_json(
                503,
                {"error": {"message": "injected catalog outage"}},
            )
            return
        if provider_id == "relay":
            self.server.request_log.append({"method": "GET", "path": path})
            payload = {
                "object": "list",
                "data": [
                    {
                        "id": MODEL_ID,
                        "object": "model",
                        "owned_by": "debrief-local-qa",
                        "max_tokens": 2048,
                    }
                ],
            }
        elif provider_id == "gemini":
            self.server.request_log.append(
                {
                    "method": "GET",
                    "path": path,
                    "catalog_provider": provider_id,
                    "auth_scheme": auth_scheme,
                }
            )
            model_id = QA_PROVIDER_MODELS[provider_id]
            payload = {
                "models": [
                    {
                        "name": f"models/{model_id}",
                        "baseModelId": model_id,
                        "displayName": "Gemini QA",
                        "supportedGenerationMethods": ["generateContent"],
                        "inputTokenLimit": 32768,
                        "outputTokenLimit": 4096,
                    }
                ]
            }
        else:
            self.server.request_log.append(
                {
                    "method": "GET",
                    "path": path,
                    "catalog_provider": provider_id,
                    "auth_scheme": auth_scheme,
                }
            )
            model_id = QA_PROVIDER_MODELS[provider_id]
            payload = {
                "data": [
                    {
                        "id": model_id,
                        "display_name": f"{provider_id.title()} QA",
                        "owned_by": f"{provider_id}-qa",
                        "max_input_tokens": 32768,
                        "max_tokens": 4096,
                    }
                ],
                "has_more": False,
            }
        self._send_json(
            200,
            payload,
        )

    def do_POST(self) -> None:  # noqa: N802 - stdlib HTTP hook
        path = urlsplit(self.path).path
        if path == "/v1/messages":
            payload = self._read_json_payload()
            if payload is not None:
                self._send_native_stream(
                    provider_id="anthropic",
                    path=path,
                    payload=payload,
                )
            return
        if (
            path.startswith("/v1/models/")
            and path.endswith(":streamGenerateContent")
        ):
            payload = self._read_json_payload()
            if payload is not None:
                self._send_native_stream(
                    provider_id="gemini",
                    path=path,
                    payload=payload,
                )
            return
        if path != "/v1/chat/completions":
            self._send_json(404, {"error": {"message": "not found"}})
            return
        if not self._authorized():
            self._send_json(401, {"error": {"message": "invalid QA credential"}})
            return
        payload = self._read_json_payload()
        if payload is None:
            return

        messages = payload.get("messages") if isinstance(payload, dict) else []
        prompt = _message_text(payload) if isinstance(payload, dict) else ""
        retry_request = (
            "同一个知识目标" in prompt
            or "【低挫败支持档位" in prompt
        )
        with self.server.failure_lock:
            failure_file = getattr(self.server, "failure_control_file", None)
            try:
                failure_control = (
                    failure_file.read_text(encoding="utf-8") if failure_file else ""
                )
                try:
                    failure_rule = json.loads(failure_control)
                except json.JSONDecodeError:
                    failure_rule = int(failure_control) if failure_control else 0
                if isinstance(failure_rule, dict):
                    remaining = int(failure_rule.get("remaining") or 0)
                    prompt_contains = str(
                        failure_rule.get("prompt_contains") or ""
                    )
                    failure_mode = str(failure_rule.get("mode") or "http")
                    failure_status = int(
                        failure_rule.get("status_code") or 503
                    )
                    failure_delay = float(
                        failure_rule.get("delay_seconds") or 0.0
                    )
                else:
                    remaining = int(failure_rule)
                    prompt_contains = ""
                    failure_mode = "http"
                    failure_status = 503
                    failure_delay = 0.0
            except (OSError, TypeError, ValueError):
                remaining = 0
                prompt_contains = ""
                failure_mode = "http"
                failure_status = 503
                failure_delay = 0.0
            should_fail = remaining > 0 and (
                not prompt_contains or prompt_contains in prompt
            )
            if should_fail and failure_file is not None:
                if prompt_contains:
                    failure_file.write_text(
                        json.dumps(
                            {
                                "remaining": remaining - 1,
                                "prompt_contains": prompt_contains,
                                "mode": failure_mode,
                                "status_code": failure_status,
                                "delay_seconds": failure_delay,
                            },
                            ensure_ascii=False,
                        ),
                        encoding="utf-8",
                    )
                else:
                    failure_file.write_text(str(remaining - 1), encoding="ascii")
        self.server.request_log.append(
            {
                "method": "POST",
                "path": self.path,
                "model": payload.get("model"),
                "max_tokens": payload.get("max_tokens"),
                "stream": bool(payload.get("stream")),
                "message_count": len(messages) if isinstance(messages, list) else 0,
                "status": (
                    200
                    if should_fail
                    and failure_mode
                    in {"partial_stream", "delay_success", "truncated_success"}
                    else 0 if should_fail and failure_mode == "timeout"
                    else failure_status if should_fail else 200
                ),
                "failure_mode": failure_mode if should_fail else "",
                "retry_request": retry_request,
                "daily_summary_request": (
                    "今天持久化下来的代码对话、课程练习和学习事件"
                    in prompt
                ),
                "runtime_evidence": "来源：debrief 本地安全沙箱" in prompt,
                "synthetic_source_secret_present": (
                    _SYNTHETIC_SOURCE_SECRET in prompt
                ),
                "synthetic_history_secret_present": (
                    _SYNTHETIC_HISTORY_SECRET in prompt
                ),
                "synthetic_source_secret_redacted": (
                    "<redacted:api-key>" in prompt
                ),
                "synthetic_history_secret_redacted": (
                    "<redacted:github-token>" in prompt
                ),
            }
        )
        if should_fail and failure_mode == "http":
            self._send_json(
                failure_status,
                {"error": {"message": "injected QA outage"}},
            )
            return
        if should_fail and failure_mode == "timeout":
            time.sleep(max(0.0, failure_delay))
            try:
                self._send_json(
                    504,
                    {"error": {"message": "injected QA timeout"}},
                )
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        if should_fail and failure_mode == "delay_success":
            time.sleep(max(0.0, failure_delay))
        response = _response_for_payload(payload)
        if (
            should_fail
            and failure_mode == "truncated_success"
            and response.rstrip().endswith("}")
        ):
            response = response.rstrip()[:-1]
        if not payload.get("stream"):
            self._send_json(
                200,
                {
                    "id": "chatcmpl-debrief-qa",
                    "object": "chat.completion",
                    "created": int(time.time()),
                    "model": MODEL_ID,
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": response},
                            "finish_reason": "stop",
                        }
                    ],
                },
            )
            return

        body = _sse_body(response)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if should_fail and failure_mode == "partial_stream":
            first_event_end = body.find(b"\n\n") + 2
            self.wfile.write(body[:first_event_end])
            self.wfile.flush()
            self.close_connection = True
            return
        self.wfile.write(body)

    def log_message(self, _format: str, *_args: Any) -> None:
        return


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18791)
    parser.add_argument("--api-key", default="sk-debrief-local-qa")
    parser.add_argument("--request-log", type=Path)
    parser.add_argument("--ready-file", type=Path)
    parser.add_argument("--failure-control-file", type=Path)
    parser.add_argument("--catalog-failures", type=int, default=0)
    args = parser.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), QAOpenAIHandler)
    server.expected_key = args.api_key
    server.request_log = _RequestLog(args.request_log)
    server.failure_lock = threading.Lock()
    server.failure_control_file = args.failure_control_file
    server.catalog_failure_lock = threading.Lock()
    server.catalog_failures_remaining = max(0, args.catalog_failures)
    if args.ready_file is not None:
        args.ready_file.parent.mkdir(parents=True, exist_ok=True)
        args.ready_file.write_text(
            json.dumps({"host": "127.0.0.1", "port": server.server_address[1]}),
            encoding="utf-8",
        )
    try:
        server.serve_forever(poll_interval=0.1)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
