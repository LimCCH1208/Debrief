"""Deterministic project-language context for course generation and rendering."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class LanguageProfile:
    name: str
    code_fence: str
    example_filename: str
    output_markers: tuple[str, ...]
    basics: str
    advanced: str
    syntax_note: str


_PROFILES = {
    "Python": LanguageProfile(
        "Python", "python", "exercise.py", ("print",),
        "变量与基础类型、条件、循环、容器、函数、模块和错误处理",
        "类与对象、上下文管理、异步、装饰器和类型注解",
        "缩进会划分代码块，中文引号和中文标点不能替代代码标点",
    ),
    "JavaScript": LanguageProfile(
        "JavaScript", "javascript", "exercise.js", ("console.log",),
        "值与变量、条件、循环、数组与对象、函数、模块和错误处理",
        "闭包、Promise、async/await、事件、原型与模块边界",
        "花括号和分号要按项目现有写法解释，不能偷换成 Python 语法",
    ),
    "TypeScript": LanguageProfile(
        "TypeScript", "typescript", "exercise.ts", ("console.log",),
        "值与变量、条件、循环、数组与对象、函数、模块及基础类型标注",
        "联合类型、泛型、接口、类型收窄、Promise 和 async/await",
        "类型标注只在项目真实使用时引入，不能把运行时行为和类型检查混为一谈",
    ),
    "Go": LanguageProfile(
        "Go", "go", "exercise.go", ("fmt.Print", "fmt.Println"),
        "变量、基础类型、条件、循环、切片与 map、函数、包和错误值",
        "结构体、接口、goroutine、channel、context 和资源生命周期",
        "显式错误返回和并发行为必须沿真实控制流解释",
    ),
    "Rust": LanguageProfile(
        "Rust", "rust", "exercise.rs", ("println!",),
        "变量、基础类型、条件、循环、集合、函数、模块和 Result",
        "所有权、借用、生命周期、trait、泛型和 async",
        "所有权与借用必须先用值的归属解释，再给术语，不能跳过前置",
    ),
    "Java": LanguageProfile(
        "Java", "java", "Exercise.java", ("System.out.print", "System.out.println"),
        "变量、基础类型、条件、循环、集合、方法、包和异常",
        "类与接口、继承、泛型、流、并发和资源管理",
        "区分类、对象和方法，不能把样板代码当成用户已经理解的前置",
    ),
    "Kotlin": LanguageProfile(
        "Kotlin", "kotlin", "exercise.kt", ("print", "println"),
        "值与变量、可空类型、条件、循环、集合、函数和包",
        "数据类、扩展函数、协程、Flow、泛型和 Java 互操作",
        "可空类型与协程只在真实证据出现时逐步引入",
    ),
    "Swift": LanguageProfile(
        "Swift", "swift", "exercise.swift", ("print",),
        "常量与变量、可选值、条件、循环、集合、函数和模块",
        "结构体、类、协议、泛型、async/await 和状态管理",
        "可选值和值语义必须绑定真实代码结果解释",
    ),
    "C": LanguageProfile(
        "C", "c", "exercise.c", ("printf",),
        "变量、基础类型、条件、循环、数组、函数、头文件和返回码",
        "指针、结构体、动态内存、文件和编译单元",
        "指针先解释地址与值的关系，不能直接堆术语",
    ),
    "C++": LanguageProfile(
        "C++", "cpp", "exercise.cpp", ("std::cout", "printf"),
        "变量、基础类型、条件、循环、容器、函数、头文件和错误处理",
        "类、模板、RAII、智能指针、并发和编译单元",
        "资源所有权要绑定构造、使用和释放的真实路径解释",
    ),
    "C#": LanguageProfile(
        "C#", "csharp", "Exercise.cs", ("Console.Write", "Console.WriteLine"),
        "变量、基础类型、条件、循环、集合、方法、命名空间和异常",
        "类与接口、LINQ、泛型、async/await 和资源释放",
        "区分编译期类型与运行时行为，并沿真实项目入口解释",
    ),
    "Ruby": LanguageProfile(
        "Ruby", "ruby", "exercise.rb", ("puts", "print"),
        "值与变量、条件、循环、数组与哈希、方法、模块和异常",
        "块、迭代器、类、mixin、元编程边界和并发",
        "隐式行为要展开成可观察步骤，不能只说语法糖",
    ),
    "PHP": LanguageProfile(
        "PHP", "php", "exercise.php", ("echo", "print"),
        "变量、基础类型、条件、循环、数组、函数、文件引入和异常",
        "类、命名空间、依赖注入、请求生命周期和异步边界",
        "区分服务端执行、请求输入和输出，绑定实际页面或接口结果",
    ),
    "Shell": LanguageProfile(
        "Shell", "bash", "exercise.sh", ("echo", "printf"),
        "命令、参数、变量、管道、条件、循环、函数和退出码",
        "进程、重定向、信号、子 shell、引用规则和错误传播",
        "每条命令都要说明输入、输出和退出码，引用规则不能略过",
    ),
    "SQL": LanguageProfile(
        "SQL", "sql", "exercise.sql", ("SELECT",),
        "表、行、列、筛选、排序、聚合、连接和事务",
        "索引、查询计划、锁、窗口函数和数据一致性",
        "把查询结果当作可观察输出，并明确数据修改语句的影响范围",
    ),
    "HTML": LanguageProfile(
        "HTML", "html", "exercise.html", ("render",),
        "文档结构、元素、属性、表单、链接和可访问语义",
        "组件边界、资源加载、响应式结构和可访问性",
        "把结构变化绑定到浏览器中可见或可读的结果",
    ),
    "CSS": LanguageProfile(
        "CSS", "css", "exercise.css", ("render",),
        "选择器、层叠、盒模型、布局、尺寸、颜色和状态",
        "Grid、Flexbox、响应式、层叠上下文、动画和性能",
        "把每条规则绑定到页面上的具体元素和可见结果",
    ),
    "TOML": LanguageProfile(
        "TOML", "toml", "pyproject.toml", (),
        "表、键、值、数组和项目元数据",
        "工具配置、入口声明和依赖约束",
        "TOML 是配置证据，不能当作 Python 代码交给运行沙箱",
    ),
}


_EXTENSION_LANGUAGE = {
    ".py": "Python", ".pyi": "Python",
    ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript",
    ".go": "Go", ".rs": "Rust", ".java": "Java", ".kt": "Kotlin", ".swift": "Swift",
    ".c": "C", ".h": "C", ".cpp": "C++", ".hpp": "C++", ".cc": "C++", ".cs": "C#",
    ".rb": "Ruby", ".php": "PHP",
    ".sh": "Shell", ".ps1": "Shell", ".bat": "Shell",
    ".sql": "SQL", ".html": "HTML", ".vue": "TypeScript", ".svelte": "TypeScript",
    ".css": "CSS", ".scss": "CSS", ".less": "CSS",
}

_MANIFEST_LANGUAGE = (
    ("pyproject.toml", "Python"), ("requirements.txt", "Python"),
    ("tsconfig.json", "TypeScript"), ("package.json", "JavaScript"),
    ("go.mod", "Go"), ("Cargo.toml", "Rust"),
    ("Package.swift", "Swift"), ("pom.xml", "Java"), ("build.gradle", "Java"),
)

_TIE_PRIORITY = {
    "TypeScript": 0, "JavaScript": 1, "Python": 2, "Go": 3, "Rust": 4,
    "Swift": 5, "Java": 6, "Kotlin": 7, "C#": 8, "C++": 9, "C": 10,
    "Ruby": 11, "PHP": 12, "Shell": 13, "SQL": 14, "HTML": 15, "CSS": 16,
}


def profile_for_language(name: str | None) -> LanguageProfile:
    return _PROFILES.get(str(name or ""), _PROFILES["Python"])


def language_for_file(filename: str | Path) -> str | None:
    return _EXTENSION_LANGUAGE.get(Path(filename).suffix.casefold())


def detect_project_language(project_path: str | Path, concepts: list[dict]) -> LanguageProfile:
    """Infer the dominant teaching language without rescanning the repository."""
    files_by_language: dict[str, set[str]] = {}
    for concept in concepts:
        filename = str(concept.get("file") or concept.get("file_path") or "").strip()
        language = language_for_file(filename)
        if language and filename:
            files_by_language.setdefault(language, set()).add(filename)

    counts = Counter({language: len(files) for language, files in files_by_language.items()})
    root = Path(project_path)
    for manifest, language in _MANIFEST_LANGUAGE:
        if (root / manifest).is_file():
            counts[language] += 2
    if not counts:
        return _PROFILES["Python"]
    language = min(
        counts,
        key=lambda item: (-counts[item], _TIE_PRIORITY.get(item, 99), item),
    )
    return _PROFILES[language]


def course_part_title(part: int, language: str | None) -> str:
    name = profile_for_language(language).name
    return {
        1: f"{name} 入门",
        2: f"你项目里的 {name}",
        3: "进阶概念",
        4: "综合复盘",
    }.get(part, f"Part {part}")
