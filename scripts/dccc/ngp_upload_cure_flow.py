from google.oauth2.service_account import Credentials
from dbt.cli.main import dbtRunner, dbtRunnerResult
import io
import time
import datetime
import pandas as pd
import re
import sys
import requests
from google.cloud import bigquery
from core_utilities.gcp_utilities import get_secret, zip_df_to_gcs_bucket
from core_utilities.van_utilities import ngp_auth_from_secret

def cure_flow_2026():
        
    ## CREDENTIALS
    # Get credentials to to post on bigquery
    secret_name = "projects/dccc-internal/secrets/demsdata-service-account/versions/latest"
    service_account = get_secret(secret_name)
    dccc_credentials = Credentials.from_service_account_info(service_account)

    # NGP credentials
    path_to_ngp_keys = "projects/dccc-internal/secrets/ngp-api-key/versions/latest"
    ngp_keys_dict = get_secret(path_to_ngp_keys)
    db = 'myc'
    auth = ngp_auth_from_secret(ngp_keys_dict, db)

    # client for bigquery queries
    client = bigquery.Client(project = 'demsdccc', credentials=dccc_credentials)

    ## STEP 1: Uploading the bulk import file to NGP
    # Running the query to select all the people we want to upload to ngp
    query = """
    select 
        person_id, national_myv_van_id, myv_van_id, sos_id, state_code, cd, first_name, middle_name, last_name, date_of_birth,
        sex, race, landline, cell, best_phone, county_name, registration_party, ballot_address, ballot_address_2, ballot_city, ballot_state,
        ballot_zip, home_address_1, home_address_2, home_city, home_state, home_zip, csm_score, dnc_dem_party_support_score, date_ballot_received
    from `demsdccc.dccc_staging.int_cure__ngp_api_upload_people`
    """
    ngp_bulk_upload_df =  client.query(query).to_dataframe()

    # Mapping NGP columns and define the payload for the bulk import API
    def send_bulk_import_to_ngp(file_url, URI, formatted_columns, van_auth):
        payload = {
            "file": {
            "fileName": "csv_upload.csv",
            "hasHeader": True,
            "hasQuotes": False,
            "sourceUrl": file_url,
            "columns": formatted_columns,
            "columnDelimiter": "Csv"
                },
                "description": "A bulk import of all new cured and rejected ballots",
                "actions": [
                    {
                        "resultFileSizeKbLimit": 100000,
                        "resourceType": "Contacts",
                        "actionType": "loadMappedFile",
                        # Including person_id in result file
                        "columnsToIncludeInResultsFile": [{ "name": "person_id" }],
                        "mappingTypes": [

                            {   # Apply External IDs
                            "name": "ApplyExternalID",
                            "resultFileColumnName": "external_id_result",
                            "fieldValueMappings": [
                                {"fieldName": "ExternalIdTypeID", "staticValue": "UniqueID"},
                                {"fieldName": "ExternalId", "columnName": "person_id"}
                                ]
                            },
                            {  # Apply CreateOrUpdateContact
                                "name": "CreateOrUpdateContact",
                                "resultFileColumnName": "contacts_result",
                                "fieldValueMappings": [
                                    {"fieldName": "FirstName", "columnName": "first_name"},
                                    {"fieldName": "MiddleName", "columnName": "middle_name"},
                                    {"fieldName": "LastName", "columnName": "last_name"},
                                    {"fieldName": "DOB", "columnName": "date_of_birth"},
                                    {"fieldName": "AddressLine1", "columnName": "home_address_1"},
                                    {"fieldName": "AddressLine2", "columnName": "home_address_2"},
                                    {"fieldName": "City", "columnName": "home_city"},
                                    {"fieldName": "StateOrProvince", "columnName": "home_state"},
                                    {"fieldName": "ZipOrPostal", "columnName": "home_zip"}
                                ]
                            },
                            {   # Apply Phones
                            "name": "Phones",
                            "resultFileColumnName": "phones_result",
                            "fieldValueMappings": [
                                {"fieldName": "Phone", "columnName": "cell"},
                                {"fieldName": "PhoneTypeID", "staticValue": "C"},
                                {"fieldName": "PhoneOptInStatusID", "staticValue": "Opt-In"},
                                {"fieldName": "CountryCode", "staticValue": "US"}
                                ]
                            },
                            {
                                "name": "Phones",
                                "resultFileColumnName": "landline_result",
                                "fieldValueMappings": [
                                    {"fieldName": "Phone", "columnName": "landline"},
                                    {"fieldName": "PhoneTypeID", "staticValue": "H"},
                                    {"fieldName": "PhoneOptInStatusID", "staticValue": "Opt-In"},
                                    {"fieldName": "CountryCode", "staticValue": "US"}
                                ]
                            },
                            {
                                "name": "Phones",
                                "resultFileColumnName": "best_phone_result",
                                "fieldValueMappings": [
                                    {"fieldName": "Phone", "columnName": "best_phone"},
                                    {"fieldName": "PhoneTypeID", "staticValue": "O"},
                                    {"fieldName": "PhoneOptInStatusID", "staticValue": "Opt-In"},
                                    {"fieldName": "CountryCode", "staticValue": "US"}
                                ]
                            },
                            {   # Apply Mailing Address
                                "name": "MailingAddress",
                                "resultFileColumnName": "mailing_address_result",
                                "fieldValueMappings": [
                                    {"fieldName": "MailingAddress", "columnName": "ballot_address"},
                                    {"fieldName": "MailingAddressLine2", "columnName": "ballot_address_2"},
                                    {"fieldName": "MailingCity", "columnName": "ballot_city"},
                                    {"fieldName": "MailingZipOrPostal", "columnName": "ballot_zip"},
                                    {"fieldName": "MailingStateOrProvince", "columnName": "ballot_state"},
                                    {"fieldName": "MailingCountryCode", "staticValue": "US"},
                                    {"fieldName": "MailingDisplayAsEntered", "staticValue": "1"}
                                ]
                        
                            },
                            {   # Apply Contact Custom Fields
                                "name": "ApplyContactCustomFields",
                                "resultFileColumnName": "custom_fields_result",
                                "fieldValueMappings": [
                                    {"fieldName": "CustomFieldGroupID", "staticValue": "8"},
                                    {"fieldName": "CF31", "columnName": "dnc_dem_party_support_score"},
                                    {"fieldName": "CF32", "columnName": "cd"},
                                    {"fieldName": "CF33", "columnName": "county_name"},
                                    {"fieldName": "CF35", "columnName": "date_ballot_received"},
                                    {"fieldName": "CF38", "columnName": "registration_party"},
                                    {"fieldName": "CF45", "columnName": "sex"},
                                    {"fieldName": "CF46", "columnName": "race"}
                                ]
                            }

                        ]
                    }
                ]
            }

        headers = {
            "accept": "application/json",
            "content-type": "application/json",
            }

        # Make the POST request
        response = requests.post(URI, json=payload, headers=headers, auth=van_auth)

        # Print the response
        print('bulk upload status',response.status_code)
        print(response.text)
        return response

    job_id_results = []
    chunk_size = 10_000 # Adjust this based on NGP's limits on bulk upload size
    URI = "https://api.securevan.com/v4/bulkImportJobs"

    for i in range(0, len(ngp_bulk_upload_df), chunk_size):
        df_chunk = ngp_bulk_upload_df.iloc[i:i + chunk_size]

        # Sends the data to a gcs bucket.
        file_url = zip_df_to_gcs_bucket(df = df_chunk, folder_destination='send_to_ngp', csv_name='csv_upload.csv', zip_file_name='stg_cure_rollup.csv.zip')

        # Creates a formatted list of columns for the bulk uploads.
        column_names = df_chunk.columns
        formatted_columns = [{"name": name} for name in column_names]

        # Uses the bulk import API to import data into ngp
        response = send_bulk_import_to_ngp(file_url, URI, formatted_columns, auth)
        job_id = response.json().get("jobId")
        
        if job_id:
            job_id_results.append(job_id)
        else:
            print("No jobId returned:", response.json())

    ## STEP 2: Checking the status of the bulk import jobs and downloading results
    all_results = []
    bulk_import_status = []

    for job_id in job_id_results:
        url = f"https://api.securevan.com/v4/bulkImportJobs/{job_id}"
        
        while True:
            print(f"Checking status for Job {job_id}...")
            response = requests.get(url, auth=auth)
            data = response.json()
            status = data.get("status")
            result_url = None
            front_end_job_id = None

            if status in ["Completed", "CompletedWithErrors"]:
                print(f"Job {job_id} finished!")
                # Get the URL from the resultFiles list
                result_files = data.get("resultFiles", [])
                if result_files:
                    result_url = result_files[0].get("url")
                    front_end_job_id = re.search(r"Contacts_(\d+)", result_url).group(1)
                    
                    # Download and process the CSV
                    file_response = requests.get(result_url)
                    df_result = pd.read_csv(io.StringIO(file_response.text))
                    df_result["job_id"] = job_id
                    df_result["front_end_job_id"] = front_end_job_id
                    all_results.append(df_result)
                    bulk_import_status.append({"job_id": job_id, "status": status, "result_url": result_url, "processed_at": datetime.datetime.now(datetime.timezone.utc), "front_end_job_id": front_end_job_id})
                break # Exit the 'while' loop and move to the next job_id
                
            elif status == "Failed":
                print(f"Job {job_id} failed with status: {status}")
                bulk_import_status.append({"job_id": job_id, "status": status, "result_url": result_url, "processed_at": datetime.datetime.now(datetime.timezone.utc), "front_end_job_id": front_end_job_id})
                break 

            elif status in ["InProgress", "Pending", "InProgressWithErrors"]:
                print(f"Job {job_id} is still in progress with status: {status}")
                time.sleep(15)

    # Combine everything if we found results
    if all_results:
        final_df = pd.concat(all_results, ignore_index=True)
        bulk_import_status_df = pd.DataFrame(bulk_import_status)
    else:
        print("No completed jobs found.")
        bulk_import_status_df = pd.DataFrame(bulk_import_status)


    ## STEP 3: Uploading bulk upload results to map ngp_id with person_id 
    # Upload the results back to bigquery. This appends to the table

    table_id_2 = "dccc-internal.prod_ngp.vopro_2026_ngp_bulk_import_status"
    client.load_table_from_dataframe(bulk_import_status_df, table_id_2)

    # Upload the results back to bigquery
    table_id = "dccc-internal.prod_ngp.vopro_2026_ngp_bulk_import_results"
    job = client.load_table_from_dataframe(final_df, table_id)
    job.result()

    timeout_seconds = 120
    start_time = time.time()

    while time.time() - start_time < timeout_seconds:

        query = """
            select distinct job_id
            from `dccc-internal.prod_ngp.vopro_2026_ngp_bulk_import_results`
            """
        
        #this makes sure that the query is not cached so we get most up to date results from view
        job_config = bigquery.QueryJobConfig(use_query_cache=False)
        job_id_check_df = client.query(query, job_config=job_config).to_dataframe()
        
        if job_id in job_id_check_df['job_id'].values:
            time.sleep(10) # Sleep for a bit to ensure data is fully available in the view before running dbt
            break

        print("Job ID not landed yet, waiting 15 seconds...")
        time.sleep(15)

    #safegaurd--want to run the model anyways
    print("Running survey question model")    
    dbt = dbtRunner()
    cli_args = ["build", "--select", "int_cure__ngp_api_upload_survey_questions"]
    res: dbtRunnerResult = dbt.invoke(cli_args)
    print(res)

    ## STEP 4: Uploading survey responses in NGP

    # After everyone has been inserted into ngp, this grabs data for the bulk upload
    query = """
    select *
    from `demsdccc.dccc_staging.int_cure__ngp_api_upload_survey_questions`
    """
    ngp_survey_question_df = client.query(query).to_dataframe()
    
    survey_results_list = []

    # Iterates through ngp_id and for the ballot status survey question it applies the updated response.
    headers = {"accept": "text/plain",
    "content-type": "application/json"}

    if ngp_survey_question_df.empty:
        print("No survey questions to insert, exiting flow.")
        return
    
    for van_id, temp in ngp_survey_question_df.groupby('van_id'):
        url = f"https://api.securevan.com/v4/people/{van_id}/canvassResponses"

        for survey_response in temp.current_survey_response_id.unique():
            payload = {
                "responses": [
                    {
                        "type": "SurveyResponse",
                        "action": "Apply",
                        "surveyQuestionId": 729220, 
                        "surveyResponseId": survey_response
                    }
                ]
            }

            try:
                response = requests.post(url, json=payload, headers=headers, auth=auth)
                response.raise_for_status()

            except requests.exceptions.RequestException as e:
                print(f"Request failed for {url}: {e}")

            survey_results_list.append({
                "van_id": van_id,
                "survey_question_id": 729220,
                "survey_response_id": survey_response,
                "timestamp": datetime.datetime.now(), 
                "status_code": response.status_code
            })

    survey_results_df = pd.DataFrame(survey_results_list)
    survey_results_df['survey_question_id'] = survey_results_df['survey_question_id'].astype(str)
    survey_results_df['status_code'] = survey_results_df['status_code'].astype(str)

    # Upload the results back to bigquery
    table_id = "dccc-internal.prod_ngp.vopro_2026_survey_question_import_status"
    job = client.load_table_from_dataframe(survey_results_df, table_id)
    job.result()