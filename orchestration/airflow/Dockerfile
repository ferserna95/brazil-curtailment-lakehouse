FROM apache/airflow:3.4.1-python3.13

# dbt and DuckDB live in their own environment, so that their versions do not clash with Airflow's.
USER root
RUN python -m venv /opt/tools && chown -R airflow /opt/tools
USER airflow
RUN /opt/tools/bin/pip install --no-cache-dir dbt-core==1.12.8 dbt-duckdb==1.12.0
