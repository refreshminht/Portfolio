
from google.cloud import secretmanager
from google.cloud import bigquery
from google.oauth2.service_account import Credentials
import asana

from internal_utilities.gcp_utilities import get_secret


ASANA_SECRET_NAME = "projects/dccc-internal/secrets/polling_calendar_2026/versions/latest"
INTERNAL_SECRET_NAME = "projects/dccc-internal/secrets/dccc-internal-dbt-service/versions/latest"

PROJECT_ID = "dccc-internal"
DATASET_ID = "src_asana"
TABLE_ID = "polling_calendar_2026"
TABLE_REF = f"{PROJECT_ID}.{DATASET_ID}.{TABLE_ID}"

ASANA_PROJECT_ID = "1209631645083091"

def get_asana_client():
    secret_client = secretmanager.SecretManagerServiceClient()
    credentials = (secret_client.access_secret_version(name=ASANA_SECRET_NAME).payload.data.decode("UTF-8"))
    configuration = asana.Configuration()
    configuration.access_token = credentials

    return asana.ApiClient(configuration)

def load_to_bigquery(all_rows):
    service_account = get_secret(INTERNAL_SECRET_NAME)
    dccc_credentials = Credentials.from_service_account_info(service_account)
    client = bigquery.Client(project=PROJECT_ID, credentials=dccc_credentials)

    job_config = bigquery.LoadJobConfig(
        autodetect=True,
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE)

    print(f"Sending {len(all_rows)} rows to BigQuery table {TABLE_REF}...")

    try:
        load_job = client.load_table_from_json(all_rows, TABLE_REF, job_config=job_config)
        load_job.result()

        print("Success! Data successfully loaded into BigQuery.")

    except Exception as e:
        print(f"Error loading data to BigQuery: {e}")
        raise

def get_asana_poll_tasks():
    api_client = get_asana_client()
    tasks_api_instance = asana.TasksApi(api_client)

    opts = {
        "project": ASANA_PROJECT_ID,
        "opt_fields": ("gid,name,custom_fields,created_by,created_by.name,completed,completed_at,created_at,notes"),
        "completed_since": "2000-01-01T00:00:00Z"
    }

    tasks = tasks_api_instance.get_tasks(opts)

    all_rows = []

    for task in tasks:
        creator_object = task.get("created_by")
        creator_name = None

        if isinstance(creator_object, dict):
            creator_name = creator_object.get("name")

        row_data = {
            "poll_id": task.get("gid"),
            "task_name": task.get("name"),
            "created_by": creator_name,
            "completed": task.get("completed"),
            "completed_at": task.get("completed_at"),
            "created_at": task.get("created_at"),
            "notes": task.get("notes"),
        }

        for custom_field in task.get("custom_fields", []):
            field_name = custom_field.get("name")

            if not field_name:
                continue

            clean_field_name = (field_name.replace(" ", "_").replace("-", "_").replace("/", "_or_").lower())
            value = custom_field.get("display_value")

            if not value and custom_field.get("date_value"):
                date_info = custom_field.get("date_value")
                if isinstance(date_info, dict):
                    value = date_info.get("date")

            row_data[clean_field_name] = value

        all_rows.append(row_data)

    load_to_bigquery(all_rows)