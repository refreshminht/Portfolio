import datetime

from google.cloud import bigquery
from googleapiclient.discovery import build

import pandas as pd
import pandas_gbq

from internal_utilities.gcp_utilities import get_secret, get_credentials

def run_query(query, client):
    # Runs query on Google BigQuery
    query_job = client.query(query).to_dataframe()
    return query_job


def get_poll_events(df):
    # Converts the analytics/campaigns polls table from bigquery into a list of dictionaries
    poll_event = []
    for poll in df['poll_id'].unique():
        temp = df[df['poll_id'] == poll]

        # if date is missing, skip poll
        start_dt = pd.to_datetime(temp['start_date'].iloc[0])
        end_dt = pd.to_datetime(temp['end_date'].iloc[0])

        if pd.isna(start_dt) or pd.isna(end_dt):
            print(f"Skipping poll {temp['poll_id'].iloc[0]} due to missing date")
            continue
        
        if end_dt < start_dt:
            print(f"Skipping poll {temp['poll_id'].iloc[0]} because end date is before start date: "f"{start_dt} to {end_dt}")
            continue

        district = temp['district'].iloc[0] or ''
        election = temp['election'].iloc[0] or ''
        pollster = temp['pollster'].iloc[0] or ''
        category = temp['category'].iloc[0] or ''
        poll_or_focus_group = temp['poll_or_focus_group'].iloc[0] or ''
        additional_descriptor = temp['additional_descriptor'].iloc[0] or ''

        if category == 'HMP':
            summary = f"{district} {election}: {pollster} {category} {poll_or_focus_group}"
        else:
            summary = f"{district} {election}: {additional_descriptor} {pollster} {category} {poll_or_focus_group}"

        poll_event.append({
            'summary': summary,
            'description': temp['poll_id'].iloc[0],
            'region': temp['region'].iloc[0],
            'start': {'date': str(start_dt)[:10]},
            'end': {'date': str(end_dt + datetime.timedelta(days=1))[:10]}
        })

    return poll_event

#API call to get polling events back from google calendar to make sure we are not duplicating
def get_all_events(service, calendar_id):
    events = []
    page_token = None

    while True:
        response = service.events().list(
            calendarId=calendar_id,
            singleEvents=True,
            maxResults=2500,
            pageToken=page_token
        ).execute()

        events.extend(response.get("items", []))

        page_token = response.get("nextPageToken")
        if not page_token:
            break

    return events

def get_existing_poll_lookup(service, regional_calendars):
    existing_events = {}

    for region, calendar_id in regional_calendars.items():
        calendar_events = get_all_events(service, calendar_id)

        for event in calendar_events:
            poll_id = (
                event.get("extendedProperties", {})
                     .get("private", {})
                     .get("poll_id")
            )

            # fallback for older events if poll_id was not saved yet
            if not poll_id:
                poll_id = event.get("description")

            if poll_id:
                existing_events[poll_id] = {
                    "event_id": event["id"],
                    "calendar_id": calendar_id,
                    "region": region,
                    "description": event.get("description"),
                    "summary": event.get("summary"),
                    "start": event.get("start", {}).get("date"),
                    "end": event.get("end", {}).get("date")
                }
    return existing_events

def poll_writer(poll_event, service, dccc_credentials):
    regional_calendars = {
        'Southern': 'southern-polling@dccc.org', 
        'Northeast': 'northeast-polling@dccc.org',
        'Mid-Atlantic': 'mid-atlantic-polling@dccc.org',
        'Midwest': 'midwest-polling@dccc.org',
        'Mountain West': 'mountain-west-polling@dccc.org',
        'Western': 'western-polling@dccc.org'
    }

    existing_events = get_existing_poll_lookup(service, regional_calendars)
    valid_poll_ids = {str(poll["description"]) for poll in poll_event}

    # Polls that are no longer in int_polling__all_polls are stale — remove them from Google Calendar
    obsolete_poll_ids = set(existing_events) - valid_poll_ids

    for poll_id in obsolete_poll_ids:
        event = existing_events.pop(poll_id)
        service.events().delete(
            calendarId=event["calendar_id"],
            eventId=event["event_id"]
        ).execute()
        print(f"Deleted obsolete event for poll_id {poll_id}")

    written_rows = []

    for poll in poll_event:
        poll_id = poll["description"]
        region = poll["region"]
        calendar_id = regional_calendars[region]

        event_body = {
            "summary": poll["summary"],
            "description": poll["description"],
            "start": {"date": poll["start"]["date"]},
            "end": {"date": poll["end"]["date"]},
            "extendedProperties": {
                "private": {
                    "poll_id": poll_id
                }
            }
        }

        existing = existing_events.get(poll_id)

        # Only treat an existing event as a match if it is in the same region/calendar.
        # If a poll_id moved regions, insert into the correct calendar rather than updating the old one.
        # and delete the old poll_id in the outdated region
        stale_event = None
        if existing and existing.get("region") != region:
            stale_event = existing
            existing = None

        if existing is None:
            for event in existing_events.values():
                if event.get("region") != region:
                    continue
                if (event["summary"] == poll["summary"]
                    and event["start"] == poll["start"]["date"]
                    and event["end"] == poll["end"]["date"]
                ):
                    existing = event
                    print(f"Found existing event for HMP poll_id {poll_id} based on summary, start, and end dates.")
                    break
        if stale_event is not None:
            old_region = stale_event.get("region")
            old_event_id = stale_event.get("event_id")
            try:
                service.events().delete(calendarId=regional_calendars[old_region], eventId=old_event_id).execute()
                print(f"Deleted stale event for poll_id {poll_id} in region {old_region}.")
                written_rows.append({
                    "poll_id": poll_id,
                    "summary": stale_event.get("summary"),
                    "region": old_region,
                    "calendar_id": regional_calendars[old_region],
                    "event_id": old_event_id,
                    "status": "deleted_stale",
                    "synced_at": datetime.datetime.now(datetime.UTC)
                })

            except Exception as e:
                print(f"Failed to delete stale event for poll_id {poll_id} in region {old_region}: {e}")

        if existing:
            needs_update = (
                existing["description"] != poll["description"] or
                existing["summary"] != poll["summary"] or
                existing["start"] != poll["start"]["date"] or
                existing["end"] != poll["end"]["date"]
            )
            event_id = existing["event_id"]

            if needs_update:
                service.events().update(calendarId=existing["calendar_id"], eventId=existing["event_id"], body=event_body).execute()
                print(f"{poll['summary']} has been updated")
                status = "updated"
                
            else:
                print(f"{poll['summary']} already matches calendar event")
                status = "no_change"

        else:
            created_event = service.events().insert(calendarId=calendar_id, body=event_body).execute()
            print(f"{poll['summary']} has just been written")

            event_id = created_event["id"]
            status = "written"

            #update local lookup in case same poll_id appears again in same run
            existing_events[poll_id] = {
                "event_id": created_event["id"],
                "calendar_id": calendar_id,
                "region": region,
                "summary": created_event.get("summary"),
                "description": created_event.get("description"),
                "start": created_event.get("start", {}).get("date") or created_event.get("start", {}).get("dateTime"),
                "end": created_event.get("end", {}).get("date") or created_event.get("end", {}).get("dateTime")
            }

            # track poll sync status into google cal
        written_rows.append({
            "poll_id": poll_id,
            "summary": poll["summary"],
            "region": region,
            "calendar_id": calendar_id,
            "event_id": event_id,
            "status": status,
            "synced_at": datetime.datetime.now(datetime.UTC)
        })

    written_poll_df = pd.DataFrame(written_rows)
    
    pandas_gbq.to_gbq(written_poll_df, "prod_polling.polling_calendar_2026_sync_tracker", project_id="dccc-internal", if_exists="append", credentials=dccc_credentials)

def dccc_polling_calendar():
    # Create credentials
    secret_name = "projects/dccc-internal/secrets/dccc-internal-dbt-service/versions/latest"
    service_file = get_secret(secret_name)
    creds = get_credentials(service_file)
    client = bigquery.Client(credentials=creds)

    service = build("calendar", "v3", credentials=creds)

    query = """SELECT * FROM `dccc-internal.prod_polling.int_polling__all_polls`"""
    df = run_query(query, client)
    poll_event = get_poll_events(df)
    poll_writer(poll_event, service, creds)
