<h1 align="center">TactiCore</h1>

<p align="center"><strong>Explore player performance, team tactics, and match history across 41 million football events.</strong></p>
<p align="center">A Big Data Analytics course project by <strong>Menna Allah Mohamd</strong> and <strong>Mohamed Tamer</strong>.</p>

<p align="center">
  <a href="#dashboard">Dashboard</a> |
  <a href="#analysis">Analysis</a> |
  <a href="#run-locally">Run locally</a> |
  <a href="#project-files">Project files</a> |
  <a href="#team-and-supervision">Team</a>
</p>

![TactiCore's stadium home screen showing its six analysis areas and keyboard controls](docs/screenshots/stadium.webp)

| Recorded football events | Business questions answered | Playing styles identified |
| :---: | :---: | :---: |
| **41,594,510** | **12** | **3** |

## Dashboard

**Coursework Overview** links competition, season range, and club filters to four KPI cards and six Plotly charts. Use it to compare results and passing accuracy across seasons, then see how individual clubs contribute to those trends.

![Coursework Overview showing Bundesliga filters, four KPIs, and charts for points and passing accuracy across seasons](docs/screenshots/coursework-overview.webp)

**What-If Analysis** compares a team's observed match averages with a scenario that changes progressive passing or middle-third ball losses. The shot estimate comes from a league-season regression and can help frame a tactical discussion.

![What-If Analysis for Liverpool comparing observed and simulated match averages](docs/screenshots/what-if.webp)

Open a player or club card to inspect performance in context. **Explainable Analytics** breaks down player ratings by skill and position, and **Historical Match Intelligence** looks for fixtures with similar conditions. The interface supports keyboard and PlayStation controller navigation, with a yellow outline marking the focused control.

## Analysis

| Stage | What we did |
| --- | --- |
| Data preparation | Validated event keys, reconciled score discrepancies, reviewed outliers, and built passing, spatial, and match-context features in PySpark. |
| Football analysis | Answered 12 questions, including how players rank within their positions and how clubs' passing accuracy changes between consecutive seasons. |
| Player clustering | Scaled player metrics and trained K-Means with PySpark MLlib. Three clusters gave the highest silhouette score among the tested values of K (0.442). |
| Tactical modelling | Mined pass-failure rules and recurring sequences, then estimated expected threat (xT) to value how actions move the ball into more dangerous areas. |

The analyses use [OpenPlay data-v0.1.0](https://github.com/nlbair/openplay/releases/tag/data-v0.1.0). Event coverage varies by match and competition, so each comparison uses the records eligible for that measure.

## Run locally

The dashboard was tested with **Python 3.13.2**. Run these commands from the repository root in PowerShell.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe dashboard.py
```

Open the local URL shown in the terminal and choose **Analyst**, then **Coursework Overview**. Keep the checked-in `data/` directory beside `dashboard.py`. Coursework Overview uses PySpark, which needs Java and, on Windows, Hadoop binaries at `C:\hadoop` or the location set in `HADOOP_HOME`.

## Project files

| File | What it covers |
| --- | --- |
| [Course report](Report_Instructor.pdf) · [Word version](Report_Instructor.docx) | Methods, results, figures, and limitations for the submission |
| [Combined analysis](analysis.ipynb) · [Stage notebooks](notebooks) | Data preparation, business questions, player models, and tactical analysis |
| [Dashboard guide](dashboard/README.md) · [Data audit](STREAMLIT_DATA_AUDIT.md) | Dashboard features and the datasets that supply them |
| [Raw data dictionary](data/raw/DATA_DICTIONARY.md) | Source columns and field definitions |

## Team and supervision

<table align="center">
  <tr>
    <td align="center">
      <a href="https://github.com/mennaaadell">
        <img src="https://avatars.githubusercontent.com/u/168998586?v=4&amp;s=160" width="88" height="88" alt="Menna Allah Mohamd's GitHub profile picture"><br>
        <strong>Menna Allah Mohamd</strong><br>
        @mennaaadell
      </a><br>
      Co-author
    </td>
    <td align="center">
      <a href="https://github.com/MohameddTamerr">
        <img src="https://avatars.githubusercontent.com/u/127758676?v=4&amp;s=160" width="88" height="88" alt="Mohamed Tamer's GitHub profile picture"><br>
        <strong>Mohamed Tamer</strong><br>
        @MohameddTamerr
      </a><br>
      Co-author
    </td>
    <td align="center">
      <a href="https://github.com/dr-ahmed-said">
        <img src="https://avatars.githubusercontent.com/u/12073686?v=4&amp;s=160" width="88" height="88" alt="Dr. Ahmed Said's GitHub profile picture"><br>
        <strong>Dr. Ahmed Said</strong><br>
        @dr-ahmed-said
      </a><br>
      Project supervisor
    </td>
  </tr>
</table>

We thank **Dr. Ahmed Said** and **Eng. Salma Maher** for assigning the project, supervising our work, and guiding us throughout the course.
