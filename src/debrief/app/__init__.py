"""Application controllers — 业务逻辑层, 跟 MainWindow 解耦.

设计原则:
- MainWindow 只负责 widget 构造 + signal wiring → controller method
- 每个 controller 是普通 Python 类, 持有 mw: MainWindow 引用读 / 写共享状态
- Controller 之间通过 MainWindow 互相找 (mw._chat_ctrl, mw._curriculum_ctrl)
"""
