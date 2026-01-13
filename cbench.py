import json
import os
import tomllib
from itertools import chain, combinations, product

from tqdm import tqdm

from benchmark import *

with open("config.json", mode="rb") as conf:
    test_config = json.load(conf)

rust_benchmarks = []
go_benchmarks = []
c_benchmarks = []
starting_dir = os.getcwd()


def validate_results(res):
    if not res:
        return False
    try:
        if res["max"] < 0.001:
            return False
    except KeyError:
        return False
    if len(res["exit_codes"]) > 10 or len(res["times"]) > 10:
        return False
    return True


def subsets_of_length(s):
    return chain.from_iterable(combinations(s, l) for l in range(0, 2))


def generate_flags(*args):
    return_list = []
    for choices in map(
        chain.from_iterable, product(*[subsets_of_length(a) for a in args])
    ):
        return_list.append(
            list(chain.from_iterable(column for column in choices if column))
        )
    return return_list


for test in test_config["benchmarks"]:
    for RUST in test_config["benchmarks"][test]["rust"]:
        os.chdir(f"{test}/rust/{RUST}")
        with open("Cargo.toml", "rb") as cargo_file:
            rust_benchmarks.append(
                RustBenchmark(
                    benchmark_candidate=RUST,
                    bin_name=tomllib.load(cargo_file)["package"]["name"],
                    other=test_config["benchmarks"][test]["hyperfine"][:],
                    bin_args=test_config["benchmarks"][test]["input"],
                    project_dir=os.getcwd(),
                )
            )
        os.chdir(starting_dir)

    for GO in test_config["benchmarks"][test]["go"]:
        go_benchmarks.append(
            GoBenchmark(
                benchmark_candidate=GO,
                setup=GO,
                other=test_config["benchmarks"][test]["hyperfine"][:],
                bin_args=test_config["benchmarks"][test]["input"],
                project_dir=os.path.abspath(f"{test}/go"),
            )
        )

    for CEE in test_config["benchmarks"][test]["c"]:
        for COMPILE in test_config["mods"]["compiler"]:
            if (
                "-pthread" in test_config["benchmarks"][test]["c"][CEE]
                or "-fopenmp" in test_config["benchmarks"][test]["c"][CEE]
            ):
                malloc = test_config["mods"]["flags"]["malloc-multi"]
            else:
                malloc = test_config["mods"]["flags"]["malloc-single"]
            for FLAGSET in generate_flags(
                test_config["mods"]["flags"]["openssf"],
                test_config["mods"]["flags"]["sanitize"],
                malloc,
            ):
                c_benchmarks.append(
                    CBenchmark(
                        benchmark_candidate=CEE,
                        setup=" ".join(
                            [COMPILE, "-x", "c"]
                            + test_config["benchmarks"][test]["c"][CEE]
                            + FLAGSET
                            + [CEE, "-o", "a.out"]
                        ),
                        other=test_config["benchmarks"][test]["hyperfine"],
                        bin_args=test_config["benchmarks"][test]["input"],
                        project_dir=os.path.abspath(f"{test}/c"),
                    )
                )

    for CEE in test_config["benchmarks"][test]["cc"]:
        if (
            "-pthread" in test_config["benchmarks"][test]["cc"][CEE]
            or "-fopenmp" in test_config["benchmarks"][test]["cc"][CEE]
        ):
            malloc = test_config["mods"]["flags"]["malloc-multi"]
        else:
            malloc = test_config["mods"]["flags"]["malloc-single"]
        for FLAGSET in generate_flags(
            test_config["mods"]["flags"]["openssf"],
            test_config["mods"]["flags"]["sanitize"],
            malloc,
        ):
            c_benchmarks.append(
                CBenchmark(
                    benchmark_candidate=CEE,
                    setup=" ".join(
                        [f"{os.path.expanduser('~')}/check-c/build/bin/clang-12", "-xc"]
                        + test_config["benchmarks"][test]["cc"][CEE]
                        + FLAGSET
                        + [CEE, "-o", "a.out"]
                    ),
                    other=test_config["benchmarks"][test]["hyperfine"],
                    bin_args=test_config["benchmarks"][test]["input"],
                    project_dir=os.path.abspath(f"{test}/cc"),
                )
            )

final_results = {"results": [], "qemu": []}
for bench in tqdm(iterable=rust_benchmarks, desc="rust"):
    os.chdir(bench.project_dir)
    bench.run_test()
    bench.cleanup()
    os.chdir(starting_dir)

for bench in tqdm(iterable=go_benchmarks, desc="go"):
    os.chdir(bench.project_dir)
    bench.run_test()
    bench.cleanup()
    os.chdir(starting_dir)

for bench in tqdm(iterable=c_benchmarks, desc="c"):
    if "-fsanitize=memtag" not in bench.setup:
        os.chdir(bench.project_dir)
        bench.run_test()
        if "-fsanitize" not in bench.setup:
            bench.run_massif()
        bench.cleanup()
        os.chdir(starting_dir)

# Run QEMU tests separately because tests can take an extremely long time
#for bench in tqdm(iterable=c_benchmarks, desc="qemu"):
#    if "-fsanitize=" in bench.setup:
#        os.chdir(bench.project_dir)
#        bench.qemu_test()
#        bench.cleanup()
#        os.chdir(starting_dir)

final_results["results"].extend([bench.results for bench in rust_benchmarks])

final_results["results"].extend([bench.results for bench in go_benchmarks])

final_results["results"].extend(
    [bench.results for bench in c_benchmarks if validate_results(bench.results)]
)
final_results["qemu"].extend(
    [bench.qemu for bench in c_benchmarks if validate_results(bench.qemu)]
)

with open("total_results.json", "w") as json_results:
    json.dump(final_results, json_results, indent=2)
