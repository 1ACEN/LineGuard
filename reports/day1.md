# Day 1 data inventory

## LG-D01

Both archives contain 86,400 observations and 30 sensor tags plus `date`. The timestamps run from 2022-03-27 14:28:54 through 2022-04-01 14:28:49, with all 86,399 adjacent intervals measuring five seconds. Source timestamps carry no timezone. The original and publisher-completed files describe the same observation period. Keep both on the same side of any temporal split.

All 30 missing sensor values occur in YJJWSLL.AV_0#. Both variants have identical timestamps, and all originally observed values match. The completed file contains zero. Begin future validation with the original so that the treatment of missing values can be evaluated independently. The files have no explicit fault-label column. Fault recall and false-alarm targets require separate event evidence.

## Supplementary sources

- LG-D02 contains 50,091 observations, 55 columns and zero missing cells according to the CSV parser. Consecutive timestamps are ten minutes apart from January 1 through December 14, 2022. The publisher describes January and 58 parameters. Resolve that discrepancy before using this source for performance claims.
- LG-D03 is a labelled simulation with independent runs. Split by run for future evaluation. Its accelerated simulation clock affects how detection delay can be interpreted. [Zenodo record](https://zenodo.org/records/23892913)
- LG-D04 is a simulated hot-water boiler plant. The publisher lists a 330 MB ZIP and an inventory describing the scenarios. The download page requests registration details. [LBNL dataset](https://faultdetection.lbl.gov/dataset/simulated-boiler-plant/)
- LG-D05 contains a single Excel workbook. Kaggle lists the license as “other”. Its reuse terms and its relationship to the similarly named variables in LG-D02 need verification before using the two datasets as independent benchmarks.
