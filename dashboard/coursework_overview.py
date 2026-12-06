"""Coursework overview using the local team-season mart."""
import os
import sys
from pathlib import Path

import plotly.express as px
import streamlit as st
from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F

from data_layer import data_dir


@st.cache_resource
def assessment_spark():
    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    if os.name == "nt":
        hadoop = Path(os.environ.get("HADOOP_HOME", r"C:\hadoop"))
        if not (hadoop / "bin" / "hadoop.dll").is_file():
            raise RuntimeError("Set HADOOP_HOME to the Windows Hadoop installation used by the notebooks.")
        os.environ["HADOOP_HOME"] = str(hadoop)
        os.environ["PATH"] = str(hadoop / "bin") + os.pathsep + os.environ["PATH"]
    return (
        SparkSession.builder.appName("TactiCore Coursework Overview")
        .master("local[2]")
        .config("spark.pyspark.python", sys.executable)
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "8")
        .getOrCreate()
    )


def team_seasons(root):
    spark = assessment_spark()
    folder = Path(root)
    leagues = spark.read.parquet(str(folder / "raw/competitions.parquet")).where(
        F.col("competition_type") == "domestic_league"
    ).select("comp", "competition")
    teams = spark.read.parquet(str(folder / "raw/teams.parquet")).select("team_id", "team")
    return (
        spark.read.parquet(str(folder / "features/team_season_features.parquet"))
        .join(leagues, "comp")
        .join(teams, "team_id", "left")
        .where(
            (F.col("Matches_Played") > 0) & F.col("season").rlike(r"^[0-9]{4}$")
            & (F.substring("season", 3, 2).cast("int") == F.substring("season", 1, 2).cast("int") + 1)
        )
        .withColumn("team", F.coalesce("team", F.concat(F.lit("Club "), F.col("team_id").cast("string"))))
        .withColumn("start_year", F.substring("season", 1, 2).cast("int") + 2000)
        .withColumn("season_label", F.concat("start_year", F.lit("/"), F.substring("season", 3, 2)))
    )


@st.cache_data(show_spinner=False)
def assessment_options(root):
    return [
        tuple(row) for row in team_seasons(root).select(
            "comp", "competition", "start_year", "season_label", "team_id", "team"
        ).distinct().orderBy("competition", "start_year", "team", "team_id").collect()
    ]


def summarize(frame, *grouping):
    return (
        frame.groupBy(*grouping).agg(
            F.sum("Matches_Played").alias("Team_Matches"),
            F.sum("Total_Points_90").alias("Points"),
            F.sum("Total_Goals_For_90").alias("Goals_For"),
            F.sum("Total_Goals_Against_90").alias("Goals_Against"),
            F.sum("Event_Passes").alias("Passes"),
            F.sum("Event_Successful_Passes").alias("Completed_Passes"),
            F.sum("Event_Shots").alias("Shots"),
        )
        .withColumn("Points_Per_Match", F.try_divide("Points", "Team_Matches"))
        .withColumn("Goals_For_Per_Match", F.try_divide("Goals_For", "Team_Matches"))
        .withColumn("Goals_Against_Per_Match", F.try_divide("Goals_Against", "Team_Matches"))
        .withColumn("Goal_Difference_Per_Match",
                    F.try_divide(F.col("Goals_For") - F.col("Goals_Against"), "Team_Matches"))
        .withColumn("Shots_Per_Match", F.try_divide("Shots", "Team_Matches"))
        .withColumn("Pass_Accuracy", 100 * F.try_divide("Completed_Passes", "Passes"))
    )


@st.cache_data(show_spinner=False)
def assessment_results(root, competition, first, last, selected_team):
    scoped = team_seasons(root).where(
        (F.col("comp") == competition) & F.col("start_year").between(first, last)
    )
    if selected_team is not None:
        scoped = scoped.where(F.col("team_id") == selected_team)
    metrics = summarize(scoped).first().asDict()
    if not metrics["Team_Matches"]:
        return metrics, None, None
    seasonal = summarize(scoped, "start_year", "season_label").orderBy("start_year").toPandas()
    clubs = (
        summarize(scoped, "team_id", "team")
        .withColumn("PPM_Rank", F.dense_rank().over(Window.orderBy(F.desc("Points_Per_Match"))))
        .orderBy("PPM_Rank", "team").limit(12).toPandas()
    )
    return metrics, seasonal, clubs


@st.cache_data(show_spinner=False)
def assessment_clusters(root):
    return assessment_spark().read.parquet(
        str(Path(root) / "clustering/cluster_profiles.parquet")
    ).select("Cluster_ID", "Archetype", "Profile_Count", "Unique_Players").orderBy("Cluster_ID").toPandas()


def show_chart(fig):
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="#101f2c", plot_bgcolor="#101f2c",
        margin=dict(l=12, r=16, t=62, b=12), height=350,
    )
    st.plotly_chart(fig, theme=None, width="stretch", config={"displaylogo": False})


def render():
    root = str(data_dir())
    required = ("raw/competitions.parquet", "raw/teams.parquet", "features/team_season_features.parquet")
    if any(not (Path(root) / item).exists() for item in required):
        st.warning("Run the Spark feature-engineering notebook to generate the team-season mart.")
        return

    with st.spinner("Loading league filters…"):
        options = assessment_options(root)
    if not options:
        st.info("No domestic league seasons are available.")
        return
    leagues = dict((code, league) for code, league, *_ in options)
    c1, c2, c3, c4 = st.columns(4)
    code = c1.selectbox("Competition", list(leagues), format_func=leagues.__getitem__, key="coursework.comp")
    choices = [row for row in options if row[0] == code]
    labels = {year: label for _, _, year, label, _, _ in choices}
    years = sorted(labels)
    first = c2.selectbox("From season", years, index=max(0, len(years) - 5),
                         format_func=labels.__getitem__, key=f"coursework.first.{code}")
    ends = [year for year in years if year >= first]
    last = c3.selectbox("To season", ends, index=len(ends) - 1,
                        format_func=labels.__getitem__, key=f"coursework.last.{code}.{first}")
    names = {team_id: team for _, _, year, _, team_id, team in choices if first <= year <= last}
    club = c4.selectbox("Club", [None, *sorted(names, key=names.get)],
                        format_func=lambda value: "All clubs" if value is None else names[value],
                        key=f"coursework.club.{code}.{first}.{last}")
    with st.spinner("Aggregating the selected seasons in PySpark…"):
        metrics, seasonal, clubs = assessment_results(root, code, first, last, club)
    if seasonal is None:
        st.info("No records match these filters.")
        return

    def fmt(value, digits=2, suffix=""):
        return f"{value:,.{digits}f}{suffix}" if value is not None else "Unavailable"

    with st.container(horizontal=True):
        st.metric("Team-match records", fmt(metrics["Team_Matches"], 0), border=True)
        st.metric("Points per match", fmt(metrics["Points_Per_Match"]), border=True)
        st.metric("Goals per match", fmt(metrics["Goals_For_Per_Match"]), border=True)
        st.metric("Pass accuracy", fmt(metrics["Pass_Accuracy"], 1, "%"), border=True)
    st.caption("Team-match records count each club appearance in a match. Points use regulation results. "
               "Rates divide totals by recorded matches or attempted passes. Club charts show up to 12 clubs.")

    left, right = st.columns(2)
    with left:
        show_chart(px.line(seasonal, x="season_label", y="Points_Per_Match", markers=True,
                           title="Points per match by season",
                           labels={"season_label": "Season", "Points_Per_Match": "Points per match"}))
        show_chart(px.bar(clubs, x="team", y=["Goals_For_Per_Match", "Goals_Against_Per_Match"],
                          barmode="group", title="Scoring and conceding rates by club",
                          labels={"team": "Club", "value": "Goals per match", "variable": "Metric"})
                   .for_each_trace(lambda trace: trace.update(
                       name={"Goals_For_Per_Match": "Goals for", "Goals_Against_Per_Match": "Goals against"}[trace.name]
                   )))
        show_chart(px.scatter(clubs, x="Shots_Per_Match", y="Goals_For_Per_Match", hover_name="team",
                              title="Shot volume vs scoring",
                              labels={"Shots_Per_Match": "Shots per match", "Goals_For_Per_Match": "Goals per match"}))
    with right:
        show_chart(px.line(seasonal, x="season_label", y="Pass_Accuracy", markers=True,
                           title="Passing accuracy by season",
                           labels={"season_label": "Season", "Pass_Accuracy": "Completed passes (%)"}))
        show_chart(px.bar(clubs, x="team", y="Points_Per_Match", text="PPM_Rank",
                          title="Club ranking by points per match",
                          labels={"team": "Club", "Points_Per_Match": "Points per match", "PPM_Rank": "Rank"}))
        show_chart(px.bar(clubs, x="team", y="Goal_Difference_Per_Match", title="Goal difference per match",
                          labels={"team": "Club", "Goal_Difference_Per_Match": "Goals for minus goals against"}))

    if (Path(root) / "clustering/cluster_profiles.parquet").exists():
        st.subheader("Player archetypes")
        st.caption("This bonus view covers all modelled player-season profiles in the clustering notebook.")
        clusters = assessment_clusters(root)
        show_chart(px.bar(clusters, x="Archetype", y="Profile_Count", text="Profile_Count",
                          hover_data=["Unique_Players"], title="Profiles by K-Means archetype",
                          labels={"Profile_Count": "Player-season profiles"}))
        st.markdown(
            "- **Clearances + progressive passing** helps compare build-up involvement among defenders.\n"
            "- **Shooting volume + dispossessions** helps find active finishers for film review.\n"
            "- **Dribble attempts + dispossessions** helps compare carry-heavy players and turnover exposure."
        )
