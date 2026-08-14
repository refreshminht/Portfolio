# NGP Upload Cure flow

## Why was the flow made?
* Problem Summary

    VoPro is running a Cure program. They want to pull people whose ballots were rejected and curable in NGP and create phone banks to cure ballots.

* How the flow solves the problem

    This flow essentially takes all of the curable absentee ballots we obtain from the AVEV pipeline and uploads it into NGP so that VoPro can make calls.

* Intended audiences

    Voter Protection

## What is the flow doing?
* Flow Summary

    The flow takes voters with curable ballots with their metadata and syncs them into NGP. Once the NGP bulk import is complete, the flow reads the resulting file into a dataframe and pushes it back to BigQuery. This flow then takes the crosswalk of the newly generated NGP IDs with the original records and refreshes the int_cure__ngp_api_upload_survey_questions table. Then this flow pushes standardized rejection reasons back into NGP. 

* Key functions

    1. get_secret
    - Args: secret_name
    - Steps: The function takes the reference to where the credentials sit in the Google Cloud secret manager. The function then hits the secret API with the and decodes what is returned.
    - Returns: Credentials in a variable.
    
    2. send_bulk_import_to_ngp
    - Args: file_url, URI, formatted_columns, van_auth
    - Steps: The function maps our table with curable ballots with NGP columns and makes a post request to bulk upload this data into NGP


## Data Sourcing and Assumptions
* What are the data sources

    The data is originally sourced from the DNC's AVEV pipeline, The DCCC's data ops team standardizes and wrangles this data to make it useable to upload into NGP. 
    

* What are the assumptions for the flow to work

    The assumptions are that the int_cure__ngp_api_upload_people table only contains people who are curable and haven't been uploaded into NGP and int_cure__ngp_api_upload_survey_questions contains ngp_ids with survey question responses that have not been uploaded into NGP.


## Output
* What is the endpoint

    bulk upload: https://api.securevan.com/v4/bulkImportJobs
    bulk upload status: https://api.securevan.com/v4/bulkImportJobs/{job_id}
        we use this endpoint to see the status of the bulk import id 
        
    canvass responses upload: https://api.securevan.com/v4/people/{van_id}/canvassResponses


* What is being sent to the endpoint
    bulk import: int_cure__ngp_api_upload_people
    canvass responses: int_cure__ngp_api_upload_survey_questions