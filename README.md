# ParhoPay – Abhi parho, paise baad mein do (Study now, pay later)

**Educational prototype for Assignment 4, Financial Innovation and Technology.**
Not a real lender and not financial advice. All data is simulated.

**Submitted to:** Madiha Islam

| Name | Registration no. |
|---|---|
| Bilal Butt | FA23-BAF-113 |
| Mirza Ahmad Mawa | FA23-BAF-049 |
| Ameer Hassan | FA23-BAF-099 |
| Shanoor Zaman | FA23-BAF-100 |

## Live app
https://parhopay.streamlit.app

## The idea
ParhoPay is a **Buy Now Pay Later (BNPL)** platform for Pakistani university students.
Students buy a laptop, phone, books or a course, or pay a semester fee, and split it into
3, 4 or 6 **interest-free** instalments. Partner shops and universities pay ParhoPay a fee
for each sale. A Student Score built from alternative data decides who is approved.

## What the app shows
| Tab | Purpose |
|---|---|
| Checkout | Splits any price into an instalment plan |
| Student Score | Alternative credit score, decision and spending limit |
| Revenue Model | Revenue and costs per order and per year (matches the Assignment 3 report) |
| Portfolio | Scores 300 simulated students; accepts an uploaded CSV with the same columns |
| All 12 Models | Where each of the 12 course fintech models fits in ParhoPay |

## Files
- `app.py` – the Streamlit application
- `requirements.txt` – Python libraries
- `.streamlit/config.toml` – the app's colour theme
- `data/sample_customers.csv` – simulated customer data (no real people)

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```
