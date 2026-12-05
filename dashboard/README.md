# TactiCore

TactiCore runs against the local OpenPlay Parquet snapshot and saved notebook results. Start Streamlit from the dashboard folder so it reads the project's dark theme configuration.

    cd dashboard
    ..\.venv\Scripts\python.exe -m pip install -r requirements.txt
    ..\.venv\Scripts\python.exe -m streamlit run app.py

Use **Analyst** in the stadium navigation to open the full workspace. Player and team profiles also remain reachable through the original Home cards and Club Explorer. Home's stadium can be rotated by dragging or using the arrow keys.

- **What-If Analysis** compares observed match averages with a scenario. The shot estimate uses a league-season regression with a time-ordered holdout.
- **Explainable Analytics** breaks down the published technical rating by skill and position weight, with separate evidence for consistency and strong opponents.
- **Historical Match Intelligence** finds fixtures by deficit, opponent strength and regulation outcome. The possession filter uses valid paired readings. Completed-pass share is offered as a separate measure.

## Local data and analyst items

- DuckDB reads Parquet directly from the neighboring data folder or TACTICORE_DATA_DIR. Match queries scope event scans by match ID, competition, and season. The Data Explorer gets its catalog counts and observed schemas from Parquet metadata.
- Most result tables show 25 rows at a time. Saved findings and CSV exports capture the displayed result. The Report Builder can combine those results or saved Notebook 05 findings in one PDF or Excel file. For wide tables, the PDF splits columns into readable blocks and displays up to 40 rows per finding. Excel retains all captured rows.
- Analyst items are stored in .tacticore/workspace.sqlite3 outside the data directory. Set TACTICORE_WORKSPACE_DB to use another local SQLite path.
- All analytical inputs are local. [TheSportsDB](https://www.thesportsdb.com/) badge artwork is bundled in `assets/badges` and served by Streamlit. Team and competition names use initials wherever local artwork is unavailable. Dashboard charts use the installed Plotly and Streamlit packages.
- Licensed player photos are bundled in `assets/portraits` and linked to local player IDs. The source, photographer and license are listed in `assets/player_portraits.json` and shown on player profiles. Photos were resized for display. Profiles without a verified photo show initials.
- The reports show underlying sources and limitations. See ../STREAMLIT_DATA_AUDIT.md for the full dataset inventory, verified relationships and coverage.

## Original dashboard controls

Focus the stadium page and press a controller button so the browser detects it. Keyboard shortcuts include Enter to select, Esc to go back, C to compare the Home module descriptions, T to open the original tabs, and brackets to switch tabs.
