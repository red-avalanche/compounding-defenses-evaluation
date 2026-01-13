import json
import os
import subprocess

import msparser


class BaseBenchmark:
    def __init__(self):
        if os.getenv("BENCHMARK_DEBUG") == "1":
            self.test_command = ["hyperfine", "--export-json", "tmp.json", "--runs", "1", "--time-unit", "microsecond"]
        else:
            self.test_command = ["hyperfine", "--export-json", "tmp.json", "--runs", "30", "--time-unit", "microsecond", "--warmup", "5"]
        self.qemu_command = self.test_command[:]
        self.results = {}
        self.qemu = None

    def _set_mods(self):
        OPENSSF = 0
        OPENSSF_PRODUCTION = 1
        ASAN = 2
        HWASAN = 3
        FFMALLOC = 4
        MARKUS = 5

        mods = [0,0,0,0,0,0]
        if "-U_FORTIFY_SOURCE" in self.setup:
            mods[OPENSSF]=1
        if any(s in self.setup for s in ("-fno-delete-null-pointer-checks","-fno-strict-overflow","-fno-strict-aliasing","-ftrivial-auto-var-init=zero")):
            mods[OPENSSF_PRODUCTION]=1
        if "-fsanitize=address" in self.setup:
            mods[ASAN]=1
        if "-fsanitize=hwaddress" in self.setup:
            mods[HWASAN]=1
        if "libffmalloc" in self.setup:
            mods[FFMALLOC]=1
        if "libgc" in self.setup:
            mods[MARKUS]=1
        
        return "".join(str(mods))

    def run_test(self):
        #print(f"Setup: {self.setup}\nCWD: {os.getcwd()}")
        subprocess.check_output(self.setup.split(), stderr=subprocess.DEVNULL)
        try:
            #print(f"Test command now {self.test_command}")
            subprocess.check_output(self.test_command)
            with open("tmp.json", "rb") as results_json:
                run_data = json.load(results_json)
            self.results = run_data["results"][0]
            os.remove("tmp.json")
        except subprocess.CalledProcessError as e:
            print(f"The following failed:\n{self.setup}\n{e.cmd}")
            self.results = {"error_code": e.returncode}
        except:
            raise

        self.results["compilation"] = self.setup
        self.results["mod_map"] = self._set_mods()
        self.results["benchmark_candidate"] = self.benchmark_candidate

    def run_massif(self):
        pass

    def qemu_test(self):
        subprocess.check_output(
            ["qemu-aarch64-static"] + self.setup.split(), stderr=subprocess.DEVNULL
        )
        try:
            subprocess.check_output(self.qemu_command)
            with open("tmp.json", "rb") as results_json:
                run_data = json.load(results_json)
            self.qemu = run_data["results"][0]
            os.remove("tmp.json")
        except subprocess.CalledProcessError as e:
            print(f"The following failed:\n{self.setup}\n{e.cmd}")
            self.qemu = {"error_code": e.returncode}
        except:
            raise

        self.qemu["compilation"] = f"qemu-aarch64-static {self.setup}"


class RustBenchmark(BaseBenchmark):
    def __init__(
        self, benchmark_candidate: str, bin_name: str, other: list[str], bin_args: str, project_dir: str
    ):
        super().__init__()
        self.benchmark_candidate = benchmark_candidate
        if len(self.test_command) > 9:
            raise Exception(f"test_command already exists: {self.test_command}")
        self.project_dir = project_dir
        self.setup = "cargo build --release --quiet"
        self.bin_name = bin_name
        self.bin_args = str(bin_args).replace('TESTPATH',f'{os.path.abspath(f"{project_dir}/../..")}')
        self.test_command += other + [f"./target/release/{self.bin_name} {self.bin_args}"]

    def cleanup(self):
        subprocess.run(
            ["cargo", "clean"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

    def run_massif(self):
        if os.getenv("BENCHMARK_DEBUG") == "1":
            self.results["massif"] = {}
            return
        subprocess.check_output(
            [
                "valgrind",
                "--tool=massif",
                f"--massif-out-file={self.benchmark_candidate}.massif.out",
                f"./target/release/{self.bin_name}",
                f"{self.bin_args}",
            ]
        )
        self.results["massif"] = msparser.parse_file(f"{self.benchmark_candidate}.massif.out")

class GoBenchmark(BaseBenchmark):
    def __init__(self, benchmark_candidate: str, setup: str, other: list[str], bin_args: str, project_dir: str):
        super().__init__()
        self.benchmark_candidate = benchmark_candidate
        self.project_dir = project_dir
        self.test_dir = os.path.abspath(f"{project_dir}/..")
        self.setup = f"go build -o a.out {setup}"
        self.bin_args = str(bin_args).replace('TESTPATH',f'{os.path.abspath(f"{project_dir}/..")}')
        self.test_command += [f"./a.out {self.bin_args}"]
        self.qemu_command += other + [
            "--runs",
            "5",
            f"qemu-aarch64-static ./a.out {self.bin_args}",
        ]

    def cleanup(self):
        subprocess.run(["go", "clean", self.benchmark_candidate])

    def run_massif(self):
        if os.getenv("BENCHMARK_DEBUG") == "1":
            self.results["massif"] = {}
            return
        subprocess.check_output(
            ["valgrind", "--tool=massif", f"--massif-out-file={self.benchmark_candidate}.massif.out"]
            + self.test_command[-1].split()
        )
        self.results["massif"] = msparser.parse_file(f"{self.benchmark_candidate}.massif.out")


class CBenchmark(BaseBenchmark):
    def __init__(self, benchmark_candidate: str, setup: str, other: list[str], bin_args: str, project_dir: str):
        super().__init__()
        self.benchmark_candidate = benchmark_candidate
        self.project_dir = project_dir
        self.test_dir = os.path.abspath(f"{project_dir}/..")
        self.setup = setup
        if "clang-12" in setup and "-fstrict-flex-arrays=3" in setup: # This option not available in clang 12
            self.setup = self.setup.replace(" -fstrict-flex-arrays=3", "")
        if "clang-12" in setup and "-ftrivial-auto-var-init=zero" in setup: # This option was removed from clang
            self.setup = self.setup.replace(" -ftrivial-auto-var-init=zero", "")
        if "-fsanitize" in setup:
            self.test_command += other + ["--ignore-failure"]
            if "clang" in setup:
                self.setup = self.setup.replace(" -static-libasan", "")
        else:
            self.test_command += other
        self.bin_args = str(bin_args).replace('TESTPATH',f'{os.path.abspath(f"{project_dir}/..")}')
        self.test_command += [f"./a.out {self.bin_args}"]
        self.qemu_command += other + [
            "--runs",
            "5",
            f"qemu-aarch64-static ./a.out {self.bin_args}",
        ]

    def cleanup(self):
        subprocess.run(["rm", "a.out"])

    def run_massif(self):
        if os.getenv("BENCHMARK_DEBUG") == "1":
            self.results["massif"] = {}
            return
        try:
            subprocess.run(
                ["valgrind", "--tool=massif", f"--massif-out-file={self.benchmark_candidate}.massif.out", "--error-exitcode=0"]
                + self.test_command[-1].split(),
                timeout=900
            )
        except subprocess.TimeoutExpired:
            return
        self.results["massif"] = msparser.parse_file(f"{self.benchmark_candidate}.massif.out")
