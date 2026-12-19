from orchestrator import orchestrate


def read_task():
    print("请输入任务（输入单独一行 end 结束）：")
    lines = []
    while True:
        line = input()
        if line.strip().lower() == "end":
            break
        lines.append(line)
    return "\n".join(lines).strip()


def main():
    print("=== AI 多模型协作平台 ===")
    print("多模型拆解任务 → 并行执行 → 交叉审查 → 整合输出")
    print("输入 exit 可退出\n")
    while True:
        task = read_task()
        if not task:
            continue
        if task.lower() in ("exit", "quit", "q"):
            print("已退出")
            break
        try:
            final = orchestrate(task)
        except Exception as e:
            print(f"[出错] {e}\n")
            continue
        print("\n" + "=" * 30 + " 最终成果 " + "=" * 30)
        print(final)
        print()


if __name__ == "__main__":
    main()
