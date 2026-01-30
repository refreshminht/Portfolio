from pathlib import Path
import yaml 
from google.cloud import bigquery
from google.oauth2.service_account import Credentials
import re

CREDENTIALS = 'service.json'
DATABASE = 'dccc-internal' 
DATASET = 'src_bigal'

# If you want to change the database name in the model naming convention
RENAMED_DATABASE = 'dccc_internal'
OUTPUT_DIR = Path(f'./models/source/{RENAMED_DATABASE}/{DATASET}/')

def get_client():
    return bigquery.Client(credentials=Credentials.from_service_account_file(CREDENTIALS))

def get_all_tables(database, dataset):
    client = get_client()
    query = f"""
    select table_name 
    from `{database}.{dataset}.INFORMATION_SCHEMA.TABLES`
    where table_type = 'BASE TABLE'
    """
    rows = client.query(query).result()
    return [r.table_name for r in rows]

def get_columns(database, dataset, table): 
    client = get_client()
    query = f"""
    select column_name
    from `{database}.{dataset}.INFORMATION_SCHEMA.COLUMNS`
    where table_name = '{table}'
    order by ordinal_position
    """
    rows = client.query(query).result()
    return [r.column_name for r in rows]

# Naming convention
def stg_model_name(renamed_database, dataset, table):
    # This renames the table if it has CamelCase to snake_case
    # I love regex!
    renamed_table = re.sub('([A-Z]+)([A-Z][a-z])',r'\1_\2', table)
    renamed_table = re.sub('([a-z0-9])([A-Z])',r'\1_\2', renamed_table).lower()
    return f"stg_{renamed_database}__{dataset}_{renamed_table}"

# Creating the SQL model
def generate_sql(source_name, table_name, columns):

    # Basically what this does is if the column name is CamelCase it converts it to snake_case
    renamed_cols = []

    for c in columns:
        bottega = re.sub('([A-Z]+)([A-Z][a-z])',r'\1_\2', c)
        clean_name = re.sub('([a-z0-9])([A-Z])',r'\1_\2', bottega).lower()

        # Only rename if the cleaned name is different
        if c == clean_name:
            col_entry = c
        else: 
            col_entry = f"{c} as {clean_name}"
        renamed_cols.append(col_entry)

    col_block = "\n".join([f"    , {c}" if i > 0 else f"     {c}" for i, c in enumerate(renamed_cols)])
    return f"""

    
with source as (
    select * from {{{{ source('{source_name}', '{table_name}') }}}}
)

, reformatted as (
    select
{col_block}
    from source
)

select * from reformatted
""".strip()

def generate_yaml(source_name, database, dataset, tables):
    """Generates a dbt source YAML file structure."""
    source_dict = {
        "version": 2,
        "sources": [
            {
                "name": source_name,
                "database": database,
                "schema": dataset,
                "tables": [{"name": t} for t in tables]
            }
        ]
    }
    # Using yaml.dump to ensure proper formatting
    return yaml.dump(source_dict, sort_keys=False, default_flow_style=False)

def main():
    print(f"Generating stg modelsfor: {DATASET}...")
    
    tables = get_all_tables(DATABASE, DATASET)
    
    if not tables:
        print("No tables found!")
        return

    # 1. Generate the .yml file first
    print(f"Generating source YAML...")
    yaml_content = generate_yaml(DATASET, DATABASE, DATASET, tables)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / f"_stg_{RENAMED_DATABASE}__sources.yml").write_text(yaml_content)

    # 2. Loop and generate .sql files
    for table in tables:
        try:
            columns = get_columns(DATABASE, DATASET, table)
            if not columns: continue

            model_name = stg_model_name(RENAMED_DATABASE, DATASET, table)
            sql = generate_sql(DATASET, table, columns)

            output_path = OUTPUT_DIR / f"{model_name}.sql"
            output_path.write_text(sql)
            print(f"Generated {model_name}.sql")
            
        except Exception as e:
            print(f"Error processing {table}: {e}")

    print(f"\n✨ Done! Files saved to: {OUTPUT_DIR}")

if __name__ == "__main__":
    main()