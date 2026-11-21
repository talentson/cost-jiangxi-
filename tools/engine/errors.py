# -*- coding: utf-8 -*-
"""计价体系级错误的共同根（Chief 2026-11-19 定）。

为什么要有根：错误类型各自为政时，**每个调用方都得记得接几个基类**——
今天连着三次栽在这上面（D2 未映射专业甩栈、D3 归因错、界面 L547 补 tuple）。
有了根，出件层只需 `except PricingError` 一处，以后新增错误类型不必再通知调用方。

层次如下（`cause` 是机器可读病因，见 `pricing.cause_of`）：

    PricingError(ValueError)          ← 共同根；保留 ValueError 血统，旧 catch 不受影响
      ├─ FeeProgramError            cause="fee_program"
      │    ├─ RateMissingError      cause="rate_missing"
      │    └─ UnmappedProfessionError  cause="unmapped_profession"
      ├─ MixedSystemError           cause="mixed_system"
      └─ UnknownSystemError         cause="unknown_system"

`MixedSystemError` 语义上不是「取费程序错误」，所以**不**挂在 `FeeProgramError` 下，
而是与它平级挂在根上——两层都能接住。
"""
from __future__ import annotations


class PricingError(ValueError):
    """计价体系级错误的共同根。"""

    cause = "pricing"
