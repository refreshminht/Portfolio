# Polling Calendar 2026

## Why was the flow made?
* Problem Summary

    We needed a way to update the polling calendar with upcoming polls by region.

* How the flow solves the problem

    The flow takes the polls that are in the polling asana board and updates the polling calendar with the date ranges of the polls.

* Intended audiences

    Polling and Analytics teams.

## What is the flow doing?
* Flow Summary
    There are two main polling calendar flows. The first flow, asana_poll_tasks_sync, grabs all of the fields from the Asana Polling Calendar 2026 board. It then pushes all of this data into BQ. The next flow, polling_calendar_upload, builds the calendar service and gets previous calendar events -- where data is sourced from the int_polling__all_polls table (which is a dbt model that consists of data from the asana_poll_tasks_sync and HMP). We avoid duplications within this poll through an API call that grabs existing poll_id from the calendar. The deduping logic also accounts for the rare cases where an HMP poll is added to Asana and the poll_id changes, and we fall back on deduping on start/end date, pollster, and district. 

* Key functions

    1. get_secret
    - Args: name
    - Steps: The function takes the reference to where the credentials sit in the Google Cloud secret manager. The function then hits the secret API with the and decodes what is returned.
    - Returns: Credentials in a variable.

    2. run_query
    - Args: query, client
    - Steps: The function takes the query and initialize BigQuery client to run a BigQuery query. The function then sends the table to a dataframe. This version is needed to access a table connected to google sheets.
    - Returns: A dataframe.

    3.  get_previous_events
    - Args: client
    - Steps: Runs a query that brings back all polls along with which polls have been written.

    4. get_poll_events
    - Args: dataframe
    - Steps: Uses a for loop to create a temporary dataframe and converts the poll data to a list of dictionaries.
    - Returns: A list of dictionaries.


* Dependencies

    The flow uses the libraries datetime, pandas, and pandas_gbq. The flow also uses the google cloud library for secret manager, bigquery, and credentials. The flow also uses the google cloud api client.

## Data Sourcing and Assumptions
* What are the data sources

    The polling calendar asana board.

* What are the assumptions for the flow to work

    The assumptions are that the polls are being entered correctly on asana.

* Health checks

    Check the polling calendar to make sure that the api is not writing duplicate events.

## Output
* What is the endpoint

    The google polling calendar.

* What is being sent to the endpoint

    The polling information is being sent to the polling calendar.

* link to flow report

    NA

## Release Notes
* 1.00 Initial Release