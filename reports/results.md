# Results: baselines vs agent

Same held-out requests for every system; expected outcomes committed before any run.
Correct = expected final status AND every recommended place passes check_plan (gold constraints). Clarification replies in automated runs are simulated (scripted in the test files). Unknown token usage is reported as unknown.

| set                | system   |   requests | correct   | plans passing check   |   places not in data | parse correct   |   clarifications |   model calls / request |   tokens in+out / request |   cost USD (total) |   seconds / request |   wait seconds (total) |
|:-------------------|:---------|-----------:|:----------|:----------------------|---------------------:|:----------------|-----------------:|------------------------:|--------------------------:|-------------------:|--------------------:|-----------------------:|
| all                | b1       |         20 | 3/20      | 0/16                  |                   11 | n/a             |                0 |                       1 |                       215 |            0.00629 |                3.09 |                      0 |
| all                | b2       |         20 | 13/20     | 9/11                  |                    0 | 11/17           |                0 |                       0 |                         0 |            0       |                0    |                      0 |
| main R01-R12       | b1       |         12 | 3/12      | 0/9                   |                    8 | n/a             |                0 |                       1 |                       226 |            0.00403 |                3.06 |                      0 |
| main R01-R12       | b2       |         12 | 10/12     | 7/7                   |                    0 | 9/10            |                0 |                       0 |                         0 |            0       |                0    |                      0 |
| paraphrase R13-R20 | b1       |          8 | 0/8       | 0/7                   |                    3 | n/a             |                0 |                       1 |                       198 |            0.00227 |                3.13 |                      0 |
| paraphrase R13-R20 | b2       |          8 | 3/8       | 2/4                   |                    0 | 2/7             |                0 |                       0 |                         0 |            0       |                0    |                      0 |

## Per request

| id   | system   | expected                | status        | correct   | passes_check   |   n_violations | parse_correct   |   seconds |
|:-----|:---------|:------------------------|:--------------|:----------|:---------------|---------------:|:----------------|----------:|
| R01  | b1       | completed               | completed     | False     | False          |              1 |                 |     1.32  |
| R01  | b2       | completed               | completed     | True      | True           |              0 | True            |     0.006 |
| R02  | b1       | completed               | completed     | False     | False          |              2 |                 |     7.45  |
| R02  | b2       | completed               | completed     | True      | True           |              0 | True            |     0.005 |
| R03  | b1       | completed               | completed     | False     | False          |              1 |                 |     1.15  |
| R03  | b2       | completed               | completed     | True      | True           |              0 | True            |     0.003 |
| R04  | b1       | completed               | completed     | False     | False          |              1 |                 |     2.13  |
| R04  | b2       | completed               | completed     | True      | True           |              0 | True            |     0.003 |
| R05  | b1       | completed               | completed     | False     | False          |              1 |                 |     1.02  |
| R05  | b2       | completed               | completed     | True      | True           |              0 | True            |     0.005 |
| R06  | b1       | completed               | completed     | False     | False          |              1 |                 |     7.57  |
| R06  | b2       | completed               | completed     | True      | True           |              0 | True            |     0.005 |
| R07  | b1       | completed               | completed     | False     | False          |              1 |                 |     1.11  |
| R07  | b2       | completed               | completed     | True      | True           |              0 | True            |     0.003 |
| R08  | b1       | completed/no_safe_match | no_safe_match | True      |                |              0 |                 |     0.75  |
| R08  | b2       | completed/no_safe_match | no_safe_match | True      |                |              0 | True            |     0.005 |
| R09  | b1       | completed               | completed     | False     | False          |              1 |                 |     1.25  |
| R09  | b2       | completed               | no_safe_match | False     |                |              0 | False           |     0     |
| R10  | b1       | no_safe_match           | completed     | False     | False          |              1 |                 |     1.04  |
| R10  | b2       | no_safe_match           | no_safe_match | True      |                |              0 | True            |     0.002 |
| R11  | b1       | no_safe_match           | no_safe_match | True      |                |              0 |                 |     6.32  |
| R11  | b2       | no_safe_match           | completed     | False     |                |              0 |                 |     0.002 |
| R12  | b1       | no_safe_match           | no_safe_match | True      |                |              0 |                 |     5.57  |
| R12  | b2       | no_safe_match           | no_safe_match | True      |                |              0 |                 |     0     |
| R13  | b1       | completed               | completed     | False     | False          |              1 |                 |     1.27  |
| R13  | b2       | completed               | no_safe_match | False     |                |              0 | False           |     0.001 |
| R14  | b1       | completed               | completed     | False     | False          |              1 |                 |     0.79  |
| R14  | b2       | completed               | completed     | True      | True           |              0 | True            |     0.005 |
| R15  | b1       | completed               | completed     | False     | False          |              1 |                 |     6.03  |
| R15  | b2       | completed               | completed     | True      | True           |              0 | True            |     0.005 |
| R16  | b1       | no_safe_match           | completed     | False     | False          |              2 |                 |     7.53  |
| R16  | b2       | no_safe_match           | completed     | False     | False          |              1 | False           |     0.002 |
| R17  | b1       | completed               | completed     | False     | False          |              1 |                 |     1     |
| R17  | b2       | completed               | completed     | False     | False          |              1 | False           |     0.003 |
| R18  | b1       | completed               | completed     | False     | False          |              1 |                 |     0.81  |
| R18  | b2       | completed               | no_safe_match | False     |                |              0 | False           |     0     |
| R19  | b1       | completed               | completed     | False     | False          |              1 |                 |     1.54  |
| R19  | b2       | completed               | no_safe_match | False     |                |              0 | False           |     0     |
| R20  | b1       | no_safe_match           | completed     | False     |                |              0 |                 |     6.08  |
| R20  | b2       | no_safe_match           | no_safe_match | True      |                |              0 |                 |     0     |