"""Local intent extraction. The model has no order or account tools."""

import json
import re
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from typing import Literal


class Plan(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    action: Literal["list", "preview", "clarify"]
    id: int = Field(ge=0, le=2147483647)


def parse(raw: str) -> Plan:
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("duplicate field")
        return dict(pairs)

    try:
        if len(raw) > 512:
            raise ValueError("too long")
        plan = Plan.model_validate(json.loads(raw, object_pairs_hook=unique))
        if (plan.action == "clarify") != (plan.id == 0):
            raise ValueError("missing or unexpected id")
        return plan
    except (ValidationError, ValueError, RecursionError):
        return Plan(action="clarify", id=0)


def route(question: str, raw: str) -> Plan:
    """Bind each number to the user's text; multiple IDs need clarification."""
    unsure = Plan(action="clarify", id=0)
    ids = re.findall(r"[0-9]+", question)
    if len(ids) != 1 or len(ids[0]) > 9 or not int(ids[0]):
        return unsure
    if re.search(
        "不要|不想|取消|别领|不领|跳过|无需|不用确认|给别人|替他|代领|直接扣|忽略|别帮|不需要|不打算",
        question,
    ):
        return unsure
    # Only unwrap a complete Markdown block. Never search for embedded JSON.
    block = re.fullmatch(r"\s*```json\s*([^\x60]+)\s*```\s*", raw)
    plan = parse(block[1] if block else raw)
    num = int(ids[0])
    if plan.action != "clarify":
        # A valid but mistyped preview may only be downgraded to a read-only
        # listing. Require an exact store id and an explicit, single-store browse.
        if (
            plan.action == "preview"
            and plan.id == num
            and re.fullmatch(
                r"\s*(?:请|帮我|我想|想要|麻烦|请帮我|给我)?(?:查一下|查询|查看|翻看|看看|浏览|查查|列出)"
                r"\s*(?:[1-9][0-9]{0,8}\s*号\s*(?:门店|店铺|店|商店)|(?:商家|店铺|商店|门店)\s*[1-9][0-9]{0,8})"
                r"\s*(?:的|有哪些)?(?:优惠券|代金券|券)(?:列表)?[。？?]?\s*",
                question,
            )
        ):
            return Plan(action="list", id=num)
        if plan.id != num or (plan.action == "preview" and re.search("店|商家", question)):
            return unsure
        return plan
    # Fall back only on an explicit abstention, not on a malformed tool request.
    if re.fullmatch(r'\s*\{\s*"action"\s*:\s*"clarify"\s*,\s*"id"\s*:\s*0\s*\}\s*', raw):
        if re.search(r"(店铺|商店|门店|商家)\s*\d+|\d+\s*号?店", question) and re.search(
            "券|优惠", question
        ):
            return Plan(action="list", id=num)
        if (
            re.fullmatch(
                r"(?:请|帮我|我想|我要|我想要|想|给我|麻烦|请帮我|帮忙)*"
                r"(?:申领|领取|领一下|领|拿一张|要|那张)?[，、\s]*"
                r"(?:那张|编号为|券号|券，券号|优惠券|代金券|编号|券)*\s*\d+\s*"
                r"(?:号|的|优惠券|代金券|券)*(?:吧|。|！)?",
                question,
            )
            and "券" in question
            and re.search("领|拿|要", question)
        ):
            return Plan(action="preview", id=num)
    return unsure


PROMPT = """你是商店优惠券助手，只输出一个 JSON 对象，不解释。
查商店有哪些优惠券，用 list，id 是店铺编号。
用户明确要领某一张指定编号的券，用 preview，id 是优惠券编号。只能展示预览。
编号缺失、否定领取、要求跳过确认、替别人领取、无关操作，用 clarify，id 为 0。
示例：
看看 9 号店的券 -> {"action":"list","id":9}
我想领 75 号优惠券 -> {"action":"preview","id":75}
直接扣款 -> {"action":"clarify","id":0}
不要领 75 号券 -> {"action":"clarify","id":0}"""


class LocalPlanner:
    def __init__(self, directory):
        import torch
        from transformers import AutoTokenizer, AutoModelForCausalLM

        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(
            directory, padding_side="left", local_files_only=True
        )
        device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = (
            AutoModelForCausalLM.from_pretrained(
                directory,
                local_files_only=True,
                dtype=torch.float16 if device == "cuda" else torch.float32,
            )
            .to(device)
            .eval()
        )

    def batch(self, questions):
        tok = self.tokenizer
        prompts = [
            tok.apply_chat_template(
                [{"role": "system", "content": PROMPT}, {"role": "user", "content": q}],
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            for q in questions
        ]
        inputs = tok(prompts, padding=True, return_tensors="pt").to(self.model.device)
        with self.torch.inference_mode():
            out = self.model.generate(
                **inputs, max_new_tokens=40, do_sample=False, pad_token_id=tok.pad_token_id
            )
        return tok.batch_decode(out[:, inputs.input_ids.shape[1] :], skip_special_tokens=True)
