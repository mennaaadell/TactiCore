# TactiCore

TactiCore is a football analytics project built by **Mohamed Tamer** and **Menna Allah Mohamd** for the Big Data Analytics course. We used PySpark to process **41,594,510 recorded events** from 26,547 fixtures in the OpenPlay dataset, then built a Streamlit dashboard to explore the results.

## What we built

- **Data preparation and analysis** — We validated event keys, reconciled score discrepancies, audited outliers, and engineered features for passing, spatial play and match context. The notebooks answer 12 business questions, including player ranking and changes in club passing accuracy across consecutive seasons.
- **Player and tactical models** — We benchmarked players by position, clustered playing styles with PySpark MLlib, mined pass-failure rules and tactical sequences, and modelled expected threat from passes and shots. K-Means with three clusters had the highest silhouette score among the tested values of K (0.442).
- **Interactive dashboard** — Coursework Overview links four filters to four KPI cards and six Plotly charts. The wider dashboard includes player and club cards, match evidence, scenario analysis, report exports and PlayStation controller navigation.

## Run locally

The dashboard was tested with **Python 3.13.2**. From the repository root on Windows, run:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe dashboard.py
```

Open the URL shown in the terminal. Select **Analyst → Coursework Overview** to see the linked filters, charts and clustering results. Keep the checked-in `data/` directory beside `dashboard.py`. Coursework Overview also uses PySpark, which needs Java and, on Windows, the Hadoop binaries at `C:\hadoop` or the location set in `HADOOP_HOME`.

## Reports, notebooks and data

- [Concise course report](Report_Instructor.pdf) and its [editable Word version](Report_Instructor.docx)
- [Analysis notebooks](notebooks), from dataset exploration through recommendations
- [Dashboard documentation](dashboard/README.md)
- [Data audit](STREAMLIT_DATA_AUDIT.md) and [raw data dictionary](data/raw/DATA_DICTIONARY.md)
- [OpenPlay data-v0.1.0](https://github.com/nlbair/openplay/releases/tag/data-v0.1.0)

The results describe the recorded events. Coverage varies by match and competition, so each comparison uses the records eligible for that measure.

## Acknowledgements

We thank **Dr. Ahmed Saied** and **Eng. Salma Maher** for assigning this project and supervising our work throughout the course.
