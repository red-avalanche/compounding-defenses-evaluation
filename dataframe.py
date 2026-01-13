import json
from datetime import timedelta

import numpy as np
import polars as pl
import polars.selectors as cs
from great_tables import GT
import xxhash
from cliffs_delta import cliffs_delta
from scipy import stats
from tqdm import tqdm
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import seaborn as sns

# times = [f'Time {i + 1}' for i in range(10)]
modmaps = [
    "[0, 0, 0, 0, 0, 0]",
    "[0, 0, 0, 0, 0, 1]",
    "[0, 0, 0, 0, 1, 0]",
    "[0, 0, 0, 1, 0, 0]",
    "[0, 0, 0, 1, 0, 1]",
    "[0, 0, 0, 1, 1, 0]",
    "[0, 0, 1, 0, 0, 0]",
    "[0, 0, 1, 0, 0, 1]",
    "[0, 0, 1, 0, 1, 0]",
    "[1, 0, 0, 0, 0, 0]",
    "[1, 0, 0, 0, 0, 1]",
    "[1, 0, 0, 0, 1, 0]",
    "[1, 0, 0, 1, 0, 0]",
    "[1, 0, 0, 1, 0, 1]",
    "[1, 0, 0, 1, 1, 0]",
    "[1, 0, 1, 0, 0, 0]",
    "[1, 0, 1, 0, 0, 1]",
    "[1, 0, 1, 0, 1, 0]",
    "[1, 1, 0, 0, 0, 0]",
    "[1, 1, 0, 0, 0, 1]",
    "[1, 1, 0, 0, 1, 0]",
    "[1, 1, 0, 1, 0, 0]",
    "[1, 1, 0, 1, 0, 1]",
    "[1, 1, 0, 1, 1, 0]",
    "[1, 1, 1, 0, 0, 0]",
    "[1, 1, 1, 0, 0, 1]",
    "[1, 1, 1, 0, 1, 0]",
]


class TestSet:
    def __init__(self, dataframe_set, name):
        self.name = name
        if dataframe_set.is_empty():
            print("Dataframe is empty")
            raise
        self.rust_control_dataframe = dataframe_set.filter(
            (pl.col("lang") == "rust") & (pl.col("exit_code") == 0)
        )
        self.rust_control_dataframe_len = self.rust_control_dataframe.select(
            pl.len()
        ).item(0, 0)
        if self.rust_control_dataframe.is_empty():
            print("Rust dataframe is empty")
            raise
        self.go_control_dataframe = dataframe_set.filter(
            (pl.col("lang") == "go") & (pl.col("exit_code") == 0)
        )
        self.go_control_dataframe_len = self.go_control_dataframe.select(pl.len()).item(
            0, 0
        )
        if self.go_control_dataframe.is_empty():
            print("Go is empty")
            raise
        self.c_control_dataframe = dataframe_set.filter(
            (
                (pl.col("lang") == "gcc")
                & (pl.col("lang") != "clang")
                & (pl.col("mod_map") == "[0, 0, 0, 0, 0, 0]")
            )
        )
        self.c_control_dataframe_len = self.c_control_dataframe.select(pl.len()).item(
            0, 0
        )
        if self.c_control_dataframe.is_empty():
            print("C control is empty")
            raise
        self.c_test_dataframe = dataframe_set.join(
            pl.concat(
                [
                    self.rust_control_dataframe,
                    self.go_control_dataframe,
                    self.c_control_dataframe,
                ]
            ),
            on="uuid",
            how="anti",
        )
        self.c_test_dataframe_len = self.c_test_dataframe.select(pl.len()).item(0, 0)
        self.test_dataframes = self.get_comparisons()
        self.mod_map_statistics = self.get_counts()
        self.all_dataframe = pl.concat([self.rust_control_dataframe, self.go_control_dataframe, self.c_control_dataframe, self.c_test_dataframe])
        self.c_dataframe = pl.concat([self.c_control_dataframe, self.c_test_dataframe])

    def _get_base_dataframe(self, current_dataframe):
        return current_dataframe.filter(pl.col('exit_code') == 0).select(["mod_map", "times"]).explode('times').select(pl.col("mod_map"), pl.col("times").cast(pl.Duration(time_unit='ns')).alias("time_as_duration")).group_by("mod_map")
    def _get_compiler_dataframe(self, current_dataframe):
        return current_dataframe.filter((pl.col('exit_code') == 0) & (pl.col('mod_map') != "[0, 0, 0, 0, 0, 0]" )).select(["lang", "times"]).explode('times').select(pl.col("lang"), pl.col("times").cast(pl.Duration(time_unit='ns')).alias("time_as_duration")).group_by("lang")
    def _get_rust_dataframe(self, current_dataframe):
        return current_dataframe.filter((pl.col('exit_code') == 0) & (pl.col('lang') == 'rust')).select(["lang", "times"]).explode('times').select(pl.col("lang"), pl.col("times").cast(pl.Duration(time_unit='ns')).alias("time_as_duration")).group_by("lang")
    def _get_go_dataframe(self, current_dataframe):
        return current_dataframe.filter((pl.col('exit_code') == 0) & (pl.col('lang') == 'go')).select(["lang", "times"]).explode('times').select(pl.col("lang"), pl.col("times").cast(pl.Duration(time_unit='ns')).alias("time_as_duration")).group_by("lang")

    def _get_percent_difference(self, current_dataframe):
        control_value = current_dataframe.row(by_predicate=(pl.col("mod_map") == "[0, 0, 0, 0, 0, 0]"))[1]
        return current_dataframe.with_columns(
                (
                    ((pl.col("time_as_duration").sub(control_value).abs())
                    / ((pl.col("time_as_duration").add(control_value)).truediv(2))).mul(
                        100
                    )
                ).alias("percent_difference")
            )
    def _get_c_mean(self):
        mean_dataframe = self._get_base_dataframe(self.c_dataframe).mean()
        return self._get_percent_difference(mean_dataframe).sort(pl.col('time_as_duration'))
    def _get_all_mean(self):
        mean_dataframe = self._get_base_dataframe(self.all_dataframe).mean()
        return self._get_percent_difference(mean_dataframe).sort(pl.col('time_as_duration'))
    def _get_c_median(self):
        median_dataframe = self._get_base_dataframe(self.c_dataframe).median()
        return self._get_percent_difference(median_dataframe).sort(pl.col('time_as_duration'))
    def _get_all_median(self):
        median_dataframe = self._get_base_dataframe(self.all_dataframe).median()
        return self._get_percent_difference(median_dataframe).sort(pl.col('time_as_duration'))
    def _get_c_min(self):
        median_dataframe = self._get_base_dataframe(self.c_dataframe).min()
        return self._get_percent_difference(median_dataframe).sort(pl.col('time_as_duration'))
    def _get_all_min(self):
        median_dataframe = self._get_base_dataframe(self.all_dataframe).min()
        return self._get_percent_difference(median_dataframe).sort(pl.col('time_as_duration'))
    def _get_compiler_mean(self, all=False):
        if all:
            return self._get_compiler_dataframe(self.all_dataframe).mean().sort(pl.col('lang'))
        else:
            c_data = self._get_compiler_dataframe(self.c_dataframe).mean().sort(pl.col('lang'))
            rust_data = self._get_rust_dataframe(self.rust_control_dataframe).mean().sort(pl.col('lang'))
            go_data = self._get_go_dataframe(self.go_control_dataframe).mean().sort(pl.col('lang'))
            return pl.concat([go_data, rust_data, c_data])
    def _get_compiler_median(self, all=False):
        if all:
            return self._get_compiler_dataframe(self.all_dataframe).median().sort(pl.col('lang'))
        else:
            c_data = self._get_compiler_dataframe(self.c_dataframe).median().sort(pl.col('lang'))
            rust_data = self._get_rust_dataframe(self.rust_control_dataframe).median().sort(pl.col('lang'))
            go_data = self._get_go_dataframe(self.go_control_dataframe).median().sort(pl.col('lang'))
            return pl.concat([go_data, rust_data, c_data])
    def _get_compiler_min(self, all=False):
        if all:
            return self._get_compiler_dataframe(self.all_dataframe).min().sort(pl.col('lang'))
        else:
            c_data = self._get_compiler_dataframe(self.c_dataframe).min().sort(pl.col('lang'))
            rust_data = self._get_rust_dataframe(self.rust_control_dataframe).min().sort(pl.col('lang'))
            go_data = self._get_go_dataframe(self.go_control_dataframe).min().sort(pl.col('lang'))
            return pl.concat([go_data, rust_data, c_data])

    def output_latex(self, table_selection, to_file=None):
        sort_order = ['command', 'mod_map']
        if table_selection == 'all':
            gt_tbl = GT(self.all_dataframe.sort(sort_order))
        elif table_selection == 'all_c':
            gt_tbl = GT(self.c_dataframe.sort(sort_order))
        elif table_selection == 'mean':
            gt_tbl = GT(self._get_all_mean().select(pl.col("mod_map"), pl.col("time_as_duration").dt.to_string("polars"), pl.col("percent_difference").round_sig_figs(5))).tab_header(title=f"{self.name} Average Durations")
        elif table_selection == 'mean_c':
            gt_tbl = GT(self._get_c_mean().select(pl.col("mod_map"), pl.col("time_as_duration").dt.to_string("polars"), pl.col("percent_difference").round_sig_figs(5))).tab_header(title=f"{self.name} Average Durations", subtitle="Only C programs shown")
        elif table_selection == 'median':
            gt_tbl = GT(self._get_all_median().select(pl.col("mod_map"), pl.col("time_as_duration").dt.to_string("polars"), pl.col("percent_difference").round_sig_figs(5))).tab_header(title=f"{self.name} Median Durations")
        elif table_selection == 'median_c':
            gt_tbl = GT(self._get_c_median().select(pl.col("mod_map"), pl.col("time_as_duration").dt.to_string("polars"), pl.col("percent_difference").round_sig_figs(5))).tab_header(title=f"{self.name} Median Durations", subtitle="Only C programs shown")
        elif table_selection == 'min':
            gt_tbl = GT(self._get_all_median().select(pl.col("mod_map"), pl.col("time_as_duration").dt.to_string("polars"), pl.col("percent_difference").round_sig_figs(5))).tab_header(title=f"{self.name} Min Durations")
        elif table_selection == 'min_c':
            gt_tbl = GT(self._get_c_median().select(pl.col("mod_map"), pl.col("time_as_duration").dt.to_string("polars"), pl.col("percent_difference").round_sig_figs(5))).tab_header(title=f"{self.name} Min Durations", subtitle="Only C programs shown")
        elif table_selection == 'compiler_mean':
            gt_tbl = GT(self._get_compiler_mean().select(pl.col("lang"), pl.col("time_as_duration").dt.to_string("polars"))).tab_header(title=f"{self.name} Compiler Mean Durations")
        elif table_selection == 'compiler_median':
            gt_tbl = GT(self._get_compiler_median().select(pl.col("lang"), pl.col("time_as_duration").dt.to_string("polars"))).tab_header(title=f"{self.name} Compiler Median Durations")
        elif table_selection == 'compiler_min':
            gt_tbl = GT(self._get_compiler_min().select(pl.col("lang"), pl.col("time_as_duration").dt.to_string("polars"))).tab_header(title=f"{self.name} Compiler Min Durations")
        else:
            raise Exception('Invalid latex output selection')

        if to_file:
            with open(to_file, mode='w') as tex:
                tex.write(gt_tbl.as_latex())
        else:
            print(gt_tbl.as_latex())

    def _calculate_mann_whitney(self, set_a, set_b):
        U, pval = stats.mannwhitneyu(
            set_a, set_b, alternative="two-sided", nan_policy="raise"
        )
        z = stats.norm.ppf(pval / 2)
        delta, res = cliffs_delta(set_a, set_b)
        return {
            "u_value": U,
            "p_value": pval,
            "z_value": z,
            "effect_size": delta,
            "effect_category": res,
        }

    def _calculate_wilcoxon(self, set_a, set_b):
        U, pval = stats.wilcoxon(
            set_a, set_b, alternative="two-sided", nan_policy="raise"
        )
        z = stats.norm.ppf(pval / 2)
        delta, res = cliffs_delta(set_a, set_b)
        return {
            "u_value": U,
            "p_value": pval,
            "z_value": z,
            "effect_size": delta,
            "effect_category": res,
        }

    def _generate_independent_comparison(self, control_frame):
        return (
            self.c_test_dataframe.with_columns(
                pl.col("times")
                .map_elements(
                    lambda x: self._calculate_mann_whitney(control_frame["times"], x),
                    return_dtype=pl.Struct,
                )
                .alias("statistic_findings")
            )
            .unnest("statistic_findings")
            .with_columns(
                pl.col("median").sub(control_frame["median"]).alias("median_diff")
            )
            .with_columns(
                (
                    ((pl.col("median").sub(control_frame["median"]).abs())
                    / ((pl.col("median").add(control_frame["median"])).truediv(2))).mul(
                        100
                    )
                ).alias("percent_difference")
            )
            .with_columns(
                pl.col("times")
                .map_elements(stats.iqr, return_dtype=pl.Float64)
                .alias("iqr")
            )
            .with_columns(pl.col("effect_size").lt(0).alias("slower?"))
            .cast({pl.Int64: pl.Duration(time_unit="ns")})
            .with_columns(pl.col("times").cast(pl.List(pl.Duration(time_unit="ns"))))
            .with_columns(pl.col("iqr").cast(pl.Duration(time_unit="ns")))
        )

    def _generate_related_comparison(self, control_frame):
        return (
            self.c_test_dataframe.with_columns(
                pl.col("times")
                .map_elements(
                    lambda x: self._calculate_wilcoxon(control_frame["times"], x),
                    return_dtype=pl.Struct,
                )
                .alias("statistic_findings")
            )
            .unnest("statistic_findings")
            .with_columns(
                pl.col("median").sub(control_frame["median"]).alias("median_diff")
            )
            .with_columns(
                (
                    ((pl.col("median").sub(control_frame["median"]).abs())
                    / ((pl.col("median").add(control_frame["median"])).truediv(2))).mul(
                        100
                    )
                ).alias("percent_difference")
            )
            .with_columns(
                pl.col("times")
                .map_elements(stats.iqr, return_dtype=pl.Float64)
                .alias("iqr")
            )
            .with_columns(pl.col("effect_size").lt(0).alias("slower?"))
            .cast({pl.Int64: pl.Duration(time_unit="ns")})
            .with_columns(pl.col("times").cast(pl.List(pl.Duration(time_unit="ns"))))
            .with_columns(pl.col("iqr").cast(pl.Duration(time_unit="ns")))
        )

    def print_mannwhitney(self):
        with pl.Config(tbl_cols=-1, tbl_rows=-1):
            for row in self.rust_control_dataframe.iter_rows(named=True):
                print(
                    "Control: ",
                    row,
                    self._generate_independent_comparison(row).sort('effect_size', 'median_diff')
                )
            
    def print_wilcoxon(self):
        with pl.Config(tbl_cols=-1, tbl_rows=-1):
            for row in self.c_control_dataframe.iter_rows(named=True):
                print(
                    self._generate_related_comparison(row).sort('effect_size','median_diff')
                )

    def print_mannwhitney_mod(self):
        with pl.Config(tbl_cols=-1, tbl_rows=-1):
            for row in self.rust_control_dataframe.iter_rows(named=True):
                print(
                    "Control: ",
                    row,
                    self._generate_independent_comparison(row).sort('mod_map', 'effect_size', 'median_diff')
                )

    def print_wilcoxon_mod(self):
        with pl.Config(tbl_cols=-1, tbl_rows=-1):
            for row in self.c_control_dataframe.iter_rows(named=True):
                print(
                    "Control: ",
                    row,
                    self._generate_related_comparison(row).sort('mod_map', 'effect_size', 'median_diff')
                )

    def print_all_mod(self):
        print('====================================================== Mann Whitney =======================================================')
        self.print_mannwhitney_mod()
        print('====================================================== Wilcoxon =======================================================')
        self.print_wilcoxon_mod()
        
    def export_table(self):
        with pl.Config(tbl_cols=-1, tbl_rows=-1):
            with open(f"{self.name}.chart", 'w') as f:
                for row in self.rust_control_dataframe.iter_rows(named=True):
                    print(
                        "Control: ",
                        row,
                        self._generate_independent_comparison(row).sort('effect_size'),
                        file=f
                    )
    def export_json(self):
       pl.concat(
               [
                   self.rust_control_dataframe.select(pl.exclude('uuid')),
                   self.go_control_dataframe.select(pl.exclude('uuid')),
                   self.c_control_dataframe.select(pl.exclude('uuid')),
                   self.c_test_dataframe.select(pl.exclude('uuid'))
               ]
            ).write_json(file=f"{self.name}.json")


    def print_all(self):
        print('====================================================== Mann Whitney =======================================================')
        self.print_mannwhitney()
        print('====================================================== Wilcoxon =======================================================')
        self.print_wilcoxon()

    def print_counts(self):
        print("Rust: ", self.rust_control_dataframe_len)
        print("Go: ", self.go_control_dataframe_len)
        print("C Control: ", self.c_control_dataframe_len)
        print("C Test: ", self.c_test_dataframe_len)

    def get_comparisons(self):
        return_dict = {}
        for row in self.rust_control_dataframe.iter_rows(named=True):
            return_dict[row["benchmark_candidate"]] = (
                self._generate_independent_comparison(row)
            )
        for row in self.c_control_dataframe.iter_rows(named=True):
            return_dict[row["benchmark_candidate"]] = self._generate_related_comparison(
                row
            )
        return return_dict

    def get_counts(self):
        all_entries = pl.concat(list(self.test_dataframes.values())).filter(pl.col("p_value").lt(0.05))
        stat, p_val = stats.shapiro(all_entries["median_diff"], nan_policy='raise')
        if p_val < 0.05:
            return all_entries.group_by("mod_map").agg([pl.len().alias("count"), pl.median("median_diff").alias("mean_diff"), pl.median("percent_difference").alias("per_diff")]).sort("mean_diff")
        else:
            return all_entries.group_by("mod_map").agg([pl.len().alias("count"), pl.mean("median_diff").alias("mean_diff"), pl.mean("percent_difference").alias("per_diff")]).sort("mean_diff")

    def generate_scatter_chart(self):
        if self.mod_map_statistics.is_empty():
            self.mod_map_statistics = self.get_counts()
            
        x = range(self.mod_map_statistics.select(pl.len()).item())
        y = [ result_dataframes[self.name].c_test_dataframe.filter(pl.col("mod_map") == _map ).select("times").to_series(0).explode().to_list() for _map in self.mod_map_statistics["mod_map"] ]

        # https://stackoverflow.com/questions/34280444/python-scatter-plot-with-multiple-y-values-for-each-x
        for xe, ye in zip(x, y):
            plt.scatter([xe] * len(ye), ye)

        plt.xticks(x,rotation=45, ha='right')
        plt.axes().set_xticklabels([self.mod_map_statistics["mod_map"][n]] for n in x)
        plt.title("Execution Times of Sample Runs")
        plt.xlabel("Mod Maps")
        plt.ylabel("Execution Time [ns]")

        plt.savefig(f"{self.name}.png", bbox_inches="tight", dpi=100)
        plt.close()

    def generate_chart(self):
        # FIXME: Create scatter plot instead of bar chart of avgs, no error margin (iqr) requried, add unique dot or line of average scatter
        # FIXME: Use different colors for different languages for the dots
        # FIXME: Create human-readable map for mod parameters using acronyms or intials
        fig, ax = plt.subplots() 
        sns.stripplot(
            data=pl.concat(
                      [
                          self.rust_control_dataframe.explode("times").select(["mod_map", "times", "lang"]),
                          self.go_control_dataframe.explode("times").select(["mod_map", "times", "lang"]),
                          self.c_control_dataframe.explode("times").select(["mod_map", "times", "lang"]),
                          self.c_test_dataframe.explode("times").select(["mod_map", "times", "lang"])
                      ]
                  ),
            x="mod_map",
            y="times",
            hue="lang",
            dodge=True,
            ax=ax,
            native_scale=True
        )
        ax.set_title(self.name)
        ax.set_ylabel('Execution Time [ns]')
        ax.set_xlabel('Modifications')
        ax.tick_params(axis="x", labelrotation=90)
        fig.set_size_inches(18.5, 10.5)

        plt.savefig(f"{self.name}.png", bbox_inches="tight", dpi=100)
        plt.close()
    


    def generate_min_chart(self, go=False):
        # FIXME: Create scatter plot instead of bar chart of avgs, no error margin (iqr) requried, add unique dot or line of average scatter
        # FIXME: Use different colors for different languages for the dots
        # FIXME: Create human-readable map for mod parameters using acronyms or intials
        plt.close()
        fig, ax = plt.subplots() 
        if go:
            datapoints=pl.concat(
                      [
                          self.rust_control_dataframe,
                          self.go_control_dataframe,
                          self.c_control_dataframe,
                          self.c_test_dataframe
                      ]
                  ).filter( pl.col("exit_code") == 0).select(["mod_map", "min", "lang"])
        else:
            datapoints=pl.concat(
                      [
                          self.rust_control_dataframe,
                          self.c_control_dataframe,
                          self.c_test_dataframe
                      ]
                  ).filter( pl.col("exit_code") == 0).select(["mod_map", "min", "lang"])
        sns.swarmplot(
            data=datapoints,
            x="mod_map",
            y="min",
            hue="lang",
            dodge=True,
            ax=ax,
            size=4
        )
        if go:
            ax.set_title(f"Fastest runtimes of {self.name} including Go")
        else:
            ax.set_title(f"Fastest runtimes of {self.name}")
        ax.set_ylabel('Execution Time [ns]')
        ax.set_xlabel('Modifications')
        ax.tick_params(axis="x", labelrotation=90)
        worst_rust = self.rust_control_dataframe["min"].max()
        best_rust = self.rust_control_dataframe["min"].min()
        ax.axhline(y=worst_rust, label="Worst Rust Runtime")
        ax.axhline(y=best_rust , label="Best Rust Runtime")
        yticks = [*ax.get_yticks(), worst_rust, best_rust]
        yticklabels = [*ax.get_yticklabels(), int(worst_rust), int(best_rust)]
        yticklabels = ['{:,.2f}'.format(x/1000000000) + 'B' for x in yticks]
        ax.set_yticks(yticks, labels=yticklabels)
        x_key = '\n'.join(
                  [
                      "[1,0,0,0,0,0] - OpenSSF tl;dr",
                      "[0,1,0,0,0,0] - OpenSSF Prod",
                      "[0,0,1,0,0,0] - ASAN",
                      "[0,0,0,1,0,0] - HWASAN",
                      "[0,0,0,0,1,0] - FFMalloc",
                      "[0,0,0,0,0,1] - MarkUs"
                  ]
              )
        box_props = dict(boxstyle='round', facecolor='wheat', alpha=0.5)
        ax.text(1.005, 0, x_key, transform=ax.transAxes, fontsize=10, verticalalignment='bottom', bbox=box_props)
        fig.set_size_inches(20.5, 10.5)
        #plt.subplots_adjust(right=0.25)

        if go:
            plt.savefig(f"{self.name}_min_go.png", bbox_inches="tight", dpi=100)
        else:
            plt.savefig(f"{self.name}_min.png", bbox_inches="tight", dpi=100)
        plt.close()

    def generate_error_count(self):
        fig,ax = plt.subplots()
        total_count_df = pl.concat([
                            self.c_test_dataframe,
                            self.rust_control_dataframe,
                            self.go_control_dataframe]).select( pl.col("lang").value_counts(name="total") ).unnest("lang")
        error_count_df = pl.concat([
                            self.c_test_dataframe,
                            self.rust_control_dataframe,
                            self.go_control_dataframe]).filter( pl.col("exit_code") != 0).select( pl.col("lang").value_counts(name="error_count") ).unnest("lang")
        bar1 = sns.barplot(total_count_df, x="lang", y="total", color="darkblue")
        bar2 = sns.barplot(error_count_df, x="lang", y="error_count", color="lightblue")
        total_bar = mpatches.Patch(color='darkblue', label='Total')
        error_bar = mpatches.Patch(color='lightblue', label='Errors')
        plt.legend(handles=[total_bar, error_bar])
        ax.set_title(f"Error rate of {self.name}")
        ax.set_ylabel("Error count")
        ax.set_xlabel("Compiler")
        fig.set_size_inches(20.5, 10.5)
        plt.savefig(f"{self.name}_error.png")
        plt.close()
        
def per_diff(a, b):
    diff = a - b
    psum = a + b
    denom = psum / 2
    ratio = diff / denom
    return ratio * 100


def get_lang(compile_string):
    if "cargo" in compile_string:
        return "rust"
    elif "go build" in compile_string:
        return "go"
    elif "/usr/bin/gcc" in compile_string:
        return "gcc"
    elif "clang-18" in compile_string:
        return "clang"
    elif "clang-12" in compile_string:
        return "checked-c"


DEBUG = False

with open("16k_clean_results.json", mode="rb") as conf:
    results_file = json.load(conf)

tests = [
    "binarytrees",
    "fannkuchredux",
    "fasta",
    "knucleotide",
    "mandelbrot",
    "nbody",
    "pidigits",
    "regexredux",
    "spectralnorm",
]

# test_dataframe = pl.concat([
test_dataframe = pl.DataFrame(
    data={
        "uuid": [
            xxhash.xxh3_64_digest(f"{test['command']}{test['mod_map']}")
            for test in results_file["results"]
        ],
        "command": [test["command"] for test in results_file["results"]],
        "mean": [int(test["mean"] * 1000000000) for test in results_file["results"]],
        "stddev": [test["stddev"] for test in results_file["results"]],
        "median": [
            int(test["median"] * 1000000000) for test in results_file["results"]
        ],
        "min": [int(test["min"] * 1000000000) for test in results_file["results"]],
        "max": [int(test["max"] * 1000000000) for test in results_file["results"]],
        "exit_code": [
            stats.mode(test["exit_codes"], axis=None, keepdims=False).mode
            for test in results_file["results"]
        ],
        "compilation": [test["compilation"] for test in results_file["results"]],
        "mod_map": [test["mod_map"] for test in results_file["results"]],
        "benchmark_candidate": [
            test["benchmark_candidate"] for test in results_file["results"]
        ],
        "lang": [get_lang(test["compilation"]) for test in results_file["results"]],
        "test": [
            test["benchmark_candidate"].split(".")[0]
            for test in results_file["results"]
        ],
        "times": [
            [int(time * 1000000000) for time in test["times"]]
            for test in results_file["results"]
        ],
    },
    schema={
        "uuid": pl.Binary,
        "command": pl.String,
        "mean": pl.Duration(time_unit="ns"),
        "stddev": pl.Float64,
        "median": pl.Duration(time_unit="ns"),
        "min": pl.Duration(time_unit="ns"),
        "max": pl.Duration(time_unit="ns"),
        "exit_code": pl.Int32,
        "compilation": pl.String,
        "mod_map": pl.Enum(categories=modmaps),
        "benchmark_candidate": pl.String,
        "lang": pl.Enum(categories=["rust", "go", "gcc", "clang", "checked-c"]),
        "test": pl.Enum(categories=tests),
        "times": pl.List(inner=pl.Duration(time_unit="ns")),
    },
).with_row_index()

if DEBUG:
    print(test_dataframe)
result_dataframes = {}
row_count = 0
for test in tests:
    result_dataframes[test] = TestSet(
        test_dataframe.filter(pl.col("test") == test)
        .cast({pl.Duration: pl.Int64})
        .with_columns(pl.col("times").cast(pl.List(pl.Int64))),
        name = test        
    )
    if DEBUG:
        for k, v in result_dataframes[test].test_dataframes.items():
            with pl.Config(tbl_cols=-1):
                print(f"Comparing to: {k}", v)
            row_count += v.select(pl.count(["uuid"])).item(0, 0)
    if DEBUG:
        print(f"Rows: {row_count}")
    if DEBUG:
        print(
            result_dataframes[test].mod_map_statistics.sort(
                "mean_diff", "count", descending=[False, True]
            )
        )
#    x = result_dataframes[test].mod_map_statistics["mod_map"]
#    mod_count = result_dataframes[test].mod_map_statistics["count"]
#    mod_mean_diff = result_dataframes[test].mod_map_statistics.with_columns(
#        pl.col("mean_diff").cast(pl.Duration(time_unit="ms")).cast(pl.Float64).alias("ms")
#    )["ms"]
#    labels = result_dataframes[test].mod_map_statistics["per_diff"]

#    plt.rcParams["figure.figsize"] = (12, 12)
#    ax1 = plt.subplot(211)
#    plt.bar(x, mod_count)
#    plt.tick_params("x", labelbottom=False)
#    plt.ylabel("Count")

#    ax2 = plt.subplot(212, sharex=ax1)
#    diff_bars = plt.bar(x, mod_mean_diff)
#    plt.tick_params("x", rotation=90)
#    plt.ylabel("Avg. Diff from Control Median [ms]")
#    plt.xlabel("Combination of Build Modifications")
#    plt.bar_label(diff_bars, labels=mod_mean_diff, fmt="{:.2f}")

#    plt.savefig(f"{test}.png", bbox_inches="tight", dpi=100)
#    plt.close()
