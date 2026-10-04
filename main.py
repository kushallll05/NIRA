from core.runtime import NiraRuntime


def main() -> None:
    runtime = NiraRuntime()

    print(f"Running before start: {runtime.is_running}")

    runtime.start(max_ticks=5)

    print(f"Running after stop: {runtime.is_running}")


if __name__ == "__main__":
    main()