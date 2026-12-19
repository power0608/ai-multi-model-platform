import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

from config import MODELS, PLANNER_MODEL, REVIEWER_ORDER
from llm_client import chat

MAX_REVIEW_ROUNDS = 2  # 审查返工最多几轮，防止无限循环烧 token

MODEL_LIST_TEXT = "\n".join(
    f'- {key}: {", ".join(info["strengths"])}' for key, info in MODELS.items()
)


def extract_json(text):
    """从模型输出中提取 JSON（容错处理：剥掉代码块围栏）"""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("模型没有输出 JSON")
    return json.loads(text[start:end + 1])


def plan_task(task):
    """统筹模型把总任务拆解成子任务，并按各模型擅长领域分配"""
    prompt = (
        "你是任务统筹官。请把用户的总任务拆解为若干子任务，并为每个子任务分配最擅长的模型。\n"
        f"可用模型及擅长领域：\n{MODEL_LIST_TEXT}\n\n"
        "要求：\n"
        "1. 子任务数量 2~6 个，每个子任务要具体、可独立完成。\n"
        "2. 若子任务B需要子任务A的成果，B 的 depends_on 填 [A的id]，否则填 []。\n"
        '3. 只输出 JSON，格式：{"subtasks": [{"id": 1, "desc": "子任务描述", "model": "模型key", "depends_on": []}]}\n\n'
        f"总任务：{task}"
    )
    data = extract_json(chat(PLANNER_MODEL, [{"role": "user", "content": prompt}], temperature=0.3))
    subtasks = data["subtasks"]
    for st in subtasks:
        if st["model"] not in MODELS:
            st["model"] = PLANNER_MODEL
    return subtasks


def build_layers(subtasks):
    """按依赖关系把子任务分成若干层，同层的任务互不依赖、可并行执行"""
    layers, done = [], set()
    remaining = list(subtasks)
    while remaining:
        layer = [st for st in remaining if all(d in done for d in st.get("depends_on", []))]
        if not layer:
            raise ValueError("子任务依赖出现循环，无法调度")
        layers.append(layer)
        done.update(st["id"] for st in layer)
        remaining = [st for st in remaining if st["id"] not in done]
    return layers


def run_subtask(task, st, results):
    """执行单个子任务：带上总目标和前置成果，然后交给审查员检查"""
    print(f"  [执行] 子任务{st['id']} → {st['model']}：{st['desc']}")
    user = st["desc"]
    if st.get("depends_on"):
        context = "\n\n".join(f"【子任务{sid}的产出】\n{results[sid]}" for sid in st["depends_on"])
        user += "\n\n以下是前置子任务的成果，请在其基础上继续：\n" + context
    messages = [
        {"role": "system", "content": f"你是一名专家，负责完成任务中『{st['desc']}』这一部分。总任务目标是：{task}"},
        {"role": "user", "content": user},
    ]
    output = chat(st["model"], messages)
    return review_loop(st["model"], task, output)


def review_loop(worker_key, task, output):
    """交叉审查：换一个不同的模型检查产出，有问题就打回原作者修改"""
    reviewer = next((k for k in REVIEWER_ORDER if k != worker_key), worker_key)
    for round_no in range(1, MAX_REVIEW_ROUNDS + 1):
        print(f"  [审查] 第{round_no}轮：{reviewer} 检查 {worker_key} 的产出")
        prompt = (
            "你是质量审查员，请审查下面的产出：检查事实错误、逻辑漏洞、遗漏的任务要求、代码错误。\n"
            '整体合格则只输出 {"pass": true, "issues": []}；\n'
            '有问题则只输出 {"pass": false, "issues": ["问题1", "问题2"]}。只输出 JSON。\n\n'
            f"原始任务：{task}\n\n待审查内容：\n{output}"
        )
        data = extract_json(chat(reviewer, [{"role": "user", "content": prompt}], temperature=0.2))
        if data.get("pass"):
            print(f"  [通过] 子任务产出审查合格")
            return output
        print(f"  [返工] 发现{len(data['issues'])}个问题，打回 {worker_key} 修改")
        fix_prompt = (
            "审查员对你的产出提出了以下问题，请逐条修正后输出完整的修改版，不要输出解释：\n"
            + "\n".join(f"- {i}" for i in data["issues"])
            + "\n\n你的原产出：\n" + output
        )
        output = chat(worker_key, [{"role": "user", "content": fix_prompt}])
    return output


def merge_results(task, results, subtasks):
    """总编模型整合各部分成果，输出统一风格的最终成果"""
    desc_map = {st["id"]: st["desc"] for st in subtasks}
    parts = "\n\n".join(
        f"【子任务{sid}：{desc_map.get(sid, '')}】\n{output}" for sid, output in sorted(results.items())
    )
    prompt = (
        "你是总编。下面是多模型协作完成各子任务后的产出，"
        "请整合成一份连贯、风格统一、覆盖总任务全部要求的最终成果。"
        "直接输出最终成果本身，不要输出任何评论。\n\n"
        f"总任务：{task}\n\n各部分产出：\n{parts}"
    )
    return chat(PLANNER_MODEL, [{"role": "user", "content": prompt}], temperature=0.5)


def orchestrate(task):
    """完整流程：拆解 → 分层并行执行 → 交叉审查 → 整合输出"""
    print(f"[统筹] {PLANNER_MODEL} 正在拆解任务...")
    subtasks = plan_task(task)
    for st in subtasks:
        print(f"  - 子任务{st['id']}（{st['model']}）：{st['desc']}  依赖：{st.get('depends_on', [])}")

    results = {}
    for layer in build_layers(subtasks):
        if len(layer) == 1:
            st = layer[0]
            try:
                results[st["id"]] = run_subtask(task, st, results)
            except Exception as e:
                results[st["id"]] = f"[执行失败：{e}]"
        else:
            print(f"[并行] {len(layer)} 个互不依赖的子任务同时执行")
            with ThreadPoolExecutor(max_workers=len(layer)) as pool:
                futures = {pool.submit(run_subtask, task, st, results): st for st in layer}
                for fut in as_completed(futures):
                    st = futures[fut]
                    try:
                        results[st["id"]] = fut.result()
                    except Exception as e:
                        results[st["id"]] = f"[执行失败：{e}]"

    print("[整合] 正在汇总各部分成果...")
    return merge_results(task, results, subtasks)
