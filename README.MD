# Performance Analysis of Compounding Memory Safety Modifications for the C Language

## Overview
This repository contains the benchmarking framework and implementation adaptations used in the research paper **"Performance Analysis of Compounding Memory Safety Modifications for the C Language."** 

The study investigates the cumulative performance costs, interoperability conflicts, and protection gaps that occur when layering multiple memory-safety retrofits onto C programs. Unlike traditional research that evaluates protections in isolation, this work benchmarks compounded C defenses against natively memory-safe languages like Rust and Go using standardized cross-language tasks.

## Code Description
The provided code facilitates the automated benchmarking of various memory-safety configurations. It includes:

- **Automation Scripts**: A Python script and JSON configuration file used to manage the compilation and execution of 33 benchmark candidates across different languages and protection settings.
- **Benchmarking Tasks**: Implementations of nine tasks from the Computer Language Benchmark Games (CLBG):
    - `binarytrees`
    - `pidigits`
    - `regex-redux`
    - `fannkuch-redux`
    - `n-body`
    - `spectral-norm`
    - `mandelbrot`
    - `fasta`
    - `k-nucleotide`
- **Measurement Tools**: Integration with `hyperfine` for precise execution timing and measurement.
- **Memory Safety Mechanisms**:
    - **Checked C**: A fork of `clang 12` that uses the `3c` tool for automatic code annotation to enforce spatial safety.
    - **ASAN & HWASAN**: AddressSanitizer and Hardware-assisted ASAN for memory debugging and hardware-accelerated safety on ARM platforms.
    - **Hardened Allocators**: Implementations of MarkUs and FFMalloc to mitigate use-after-free vulnerabilities.
- **Implementation Adaptations**: A specific fork of FFMalloc modified to support the 16KB page size required by Apple Silicon platforms.

## Platform Requirements
The benchmarking suite is designed to run on the following environment:

- **Hardware**: Apple M1 (ARM 8.5 architecture) to utilize hardware-assisted features like Top-Byte Ignore (TBI) for HWASAN.
- **Operating System**: Asahi Linux (specifically version 40 with kernel 6.12.1).
- **Compilers**: `gcc-14`, `clang-18`, and the Checked C compiler.

To make running the benchmarks more accesible, a Dockerfile using `fedora:40` is included that installs and configures all dependencies.

## Running Benchmarks
### Building the Docker container
For all benchmarks to run the container must run on the `linux/arm64` platform. One can build the container with the following command:
```
docker buildx build --platform linux/arm64 .
````
Running the resulting container can be done with a command similar to the following:
```
# Assuming one is in the root of the repository
docker run -it -v $(pwd):/root <IMAGE ID>
```
The user should be dropped into a shell.

### Running the Benchmarks
To run the benchmarks from the repository root first configure a Python virtual environment and install the necessary dependencies:
```
# Assuming one is in the root of the repository
python3 -m venv .env
. .env/bin/activate
pip install -r requirements.txt
```
Then start the benchmarks by executing `cbench.py`:
```
python cbench.py
```
The benchmarks can take a long time. The benchmarks published in this study took approximately a week to execute.

To debug and ensure all benchmarks can compile one can set the `BENCHMARK_DEBUG` environment variable. This will cause `cbench.py` to skip the warmup runs, compile each test, execute each test once, and skip the Valgrind Massif analysis.
```
BENCHMARK_DEBUG=1 python cbench.py
```
### Gathering Data
To more easily gather data two helper scripts are included, `shapiro.py` and `dataframe.py`. To calculate the normality of the results one can use `shapiro.py`:
```
python3 shapiro.py
```
`shapiro.py` will read the file `16k_clean_results.json` and print statistical information about each of the tests.

## Data Analysis and Visualization

The `dataframe.py` script is designed to be used interactively to explore benchmarking results, generate statistical reports, and produce charts. To begin an interactive session, run:

```bash
python -i dataframe.py
```

Once the shell is active, you can use the following functions to view data and generate visualizations.

### Data Inspection and Statistics
- **`print_all()`**: Displays a comprehensive summary of statistical tests, including both Mann-Whitney U and Wilcoxon signed-rank tests, comparing the control groups to the various memory-safety modifications.
- **`print_counts()`**: Prints the total number of successful runs and data points available for **Rust**, **Go**, **C Control**, and **C Test** configurations.
- **`output_latex(table_selection, to_file=None)`**: Generates LaTeX-formatted tables for use in academic papers. 
    - `table_selection`: Specify the data type (e.g., `'mean'`, `'median'`, `'min'`, or `'all'`).
    - `to_file`: (Optional) Provide a filename string to save the output directly to a `.tex` file.

### Chart Generation
The following functions generate and save plots to the local directory:
- **`generate_scatter_chart()`**: Produces a scatter plot of individual execution times for every modification configuration.
- **`generate_min_chart(go=False)`**: Generates a swarmplot focusing on the minimum execution times. Set `go=True` to include **Go** language data in the comparison.
- **`generate_error_count()`**: Creates a bar chart visualizing the frequency of compilation or runtime errors across the different compilers and languages.

### Example Interactive Commands

```python
# View all statistical comparisons for binarytrees in the terminal
result_dataframes['binarytrees'].print_all()

# Check how many data points were collected for pidigits
result_dataframes['pidigits'].print_counts()

# Export a LaTeX table of mean execution times for all tests to the terminal
for test in tests: result_dataframes[test].output_latex('mean')
```
