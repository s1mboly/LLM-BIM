# From architectural instructions to BIM

This repository accompanies an experiment on converting natural-language building tasks into parameters for Revit. Start with the offline audit to check the reported scores. To generate new model responses and screenshots, follow the Dynamo workflow below.

## Data and code

| Folder | Contents |
|---|---|
| [S1](S1_Standardized_Prompt) | English prompt and expected response format |
| [S2](S2_Complete_Test_Task_Dataset) | 90 distinct tasks and a 270-row input file with three repeats per task |
| [S3](S3_Raw_Experimental_Records) | Five CSV logs of 270 runs each. DeepSeek temperatures 0, 0.6 and 1, Qwen 0.6 and GPT with temperature unspecified |
| [S4](S4_Dynamo_and_Python_Implementation) | Five Python scripts for Dynamo in Revit |
| [S5](S5_Constraint_Verification_Records) | Feasibility of 90 tasks and a post hoc audit of 270 runs with 333 CFA-eligible constraints |

Read CSV files as UTF-8 with optional BOM. Within each condition, match the task ID and repeat. Keep the condition when combining logs. The main audit covers DeepSeek at temperature 0.6. The [cross-condition CFA table](S5_Constraint_Verification_Records/Tolerance_Audit/cfa_by_condition.csv) scores parsed outputs separately for each of the five logs at 2% tolerance.

## Recompute the audit offline

From the repository root, run the following command with Python 3 (standard library only). Use a working copy because the script replaces six CSV files next to it.

```sh
python3 S5_Constraint_Verification_Records/Tolerance_Audit/rescore.py
```

The script uses the S2 task labels, the S3 DeepSeek-V4.1-Flash log at temperature 0.6 and S5 constraints.csv. Keep the repository folders together. No Revit installation or API key is needed.

**At the 2% baseline, 299 of 333 relational and derived constraints passed (CFA 89.79%). Of 270 runs, 237 passed all checks (SR 87.78%).** CFA pools individual constraint instances. It excludes direct checks on length, width, storey height and storey count, including bounds. These checks still affect SR. Category B has no eligible constraints, so its CFA is N/A.

| Relative tolerance | Satisfied / eligible | Failed runs | CFA | SR |
|---|---:|---:|---:|---:|
| 0% | 297/333 | 34 | 89.19% | 87.41% |
| 0.5% | 298/333 | 34 | 89.49% | 87.41% |
| 1% | 298/333 | 34 | 89.49% | 87.41% |
| **2%** | **299/333** | **33** | **89.79%** | **87.78%** |
| 5% | 302/333 | 31 | 90.69% | 88.52% |

The earlier audit counted three extra derived checks per T013 run. Removing those nine satisfied checks changes baseline CFA from 308/342 to 299/333. The S2 prompt specifies only basic parameters for T013. See the [audit notes](S5_Constraint_Verification_Records/Tolerance_Audit/README.txt), [overall results](S5_Constraint_Verification_Records/Tolerance_Audit/summary.csv) and [group results](S5_Constraint_Verification_Records/Tolerance_Audit/group_summary.csv).

## Run a new experiment

1. Use a dedicated empty Revit test project with basic wall and floor types and a window family loaded. Set Dynamo to **Manual** mode. Create a Python Script node using CPython3 and add inputs through IN[5]. Paste one S4 script into the node. The Revit API dependencies require the host application.
2. Check the selected model and endpoint before running. Set DEEPSEEK_API_KEY, DASHSCOPE_API_KEY (Qwen) or OPENAI_API_KEY in the environment before launching Revit. Keep credentials out of saved graphs and logs. Requests send task content to the provider and may incur charges.
3. Connect the inputs below. Choose separate writable output locations for each condition.

| Input | Value |
|---|---|
| IN[0] | Absolute path to S2/BIM_270_tasks_input_EN.csv, using the full S2 folder name |
| IN[1] | Starting row, zero-based. Start at 0 |
| IN[2] | Batch size. Start with 1 |
| IN[3] | Absolute path for a new CSV log |
| IN[4] | Absolute path to a screenshot directory |
| IN[5] | Optional API key override. Leave empty when using the environment |

4. Run once. Check the CSV for API, parsing, modelling, screenshot and rollback status. Verify the PNG before increasing the batch size. Advance the starting row by the processed batch size. Stop if rollback fails and inspect the test project.

## Contact

For questions about the experimental data, scripts or replication procedures, email [z953908249@163.com](mailto:z953908249@163.com).
