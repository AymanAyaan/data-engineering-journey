<img width="561" height="188" alt="Screenshot 2026-12-12 102211" src="https://github.com/user-attachments/assets/07e98af6-c83e-4805-b0dc-e92ae8722324" />
# Module 6 Assignment: Config-Driven Sales Reporting CLI

## 1. Exact Commands to Run from a Fresh Clone
    git clone https://github.com
    cd data-engineering-journey
    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    cp week-06/.env.example week-06/.env
    python3 week-06/report.py

## 2. Precedence Verification Commands & Output
    $ python3 week-06/report.py --top 2
    rank  item                    revenue
       1  Ilish 1kg               4560.00
       2  Miniket Chal 5kg        4341.75
    API key: sk-demo...3f9a
    17 rows counted · 6 dropped · 1 cancelled · total BDT 14030.75

    $ REPORT_TOP=3 python3 week-06/report.py
    rank  item                    revenue
       1  Ilish 1kg               4560.00
       2  Miniket Chal 5kg        4341.75
       3  Apel 1kg                1657.50
    API key: sk-demo...3f9a
    17 rows counted · 6 dropped · 1 cancelled · total BDT 14030.75

    $ REPORT_TOP=3 python3 week-06/report.py --top 2
    rank  item                    revenue
       1  Ilish 1kg               4560.00
       2  Miniket Chal 5kg        4341.75
    API key: sk-demo...3f9a
    17 rows counted · 6 dropped · 1 cancelled · total BDT 14030.75

## 3. git status Verification (.env Ignored)
    On branch main
    Untracked files:
            requirements.txt
            week-06/.env.example
            week-06/config.yaml
            week-06/report.py

## 4. Reflection: What I Nearly Hard-Coded
I nearly hard-coded the CSV input file path (week-06/data/sales_week3.csv) and the top-5 row limit directly inside read_rows() and rank(). Moving those values into DEFAULTS, config.yaml, environment variables, and argparse flags stopped me because it allows anyone to run the same report on different files or top-N limits without touching the source code.
