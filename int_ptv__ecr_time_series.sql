{{
  config(
    materialized = 'table',
    )
}}

with stg_electorate_composition as (
  select
    cycle_year,
    cd,
    cycle_county_name,
    cycle_media_market,
    cycle_custom_geo,
    cycle_age_cat_simple,
    cycle_sex,
    cycle_race,
    cycle_race_ethnicity,
    cycle_college_graduate_binary,
    cycle_college_graduate_race_binary,
    cycle_party_reg,
    cycle_party_modeled,
    cycle_party_combined,
    weeks_to_eday,
    cycle_registered_voters,
    cycle_voted_voters,
    cycle_registered_voters_turnout,
    cycle_registered_voters_support

  from {{ref('int_ptv__electorate_composition_scores')}}
),

demo as (
  select
    cycle_year,
    cd,
    cycle_registered_voters,
    cycle_voted_voters,
    cycle_registered_voters_turnout,
    cycle_registered_voters_support,
    cycle_county_name,
    cycle_custom_geo,

    case when cycle_party_reg = 'Independent/Other' then 'Independent / Other'
         else cycle_party_reg end as cycle_party_reg,
    case when cycle_party_modeled = 'Modeled Democrat' then 'Democrat'
         when cycle_party_modeled = 'Modeled Republican' then 'Republican'
         when cycle_party_modeled = 'Modeled Independent/Other' then 'Independent / Other'
         else cycle_party_modeled end as cycle_party_modeled,
    case when cycle_party_combined = 'Independent/Other' then 'Independent / Other'
         else cycle_party_combined end as cycle_party_combined,

    cycle_sex,

    case
      when cd = 'CA-45' and cycle_race_ethnicity = 'Vietnamese' then 'Vietnamese'
      when cd = 'CA-45' and cycle_race = 'AANHPI' and cycle_race_ethnicity != 'Vietnamese' then 'Other AANHPI'
      when cd = 'FL-27' and cycle_race_ethnicity = 'Cuban' then 'Cuban Hisp / Latino'
      when cd = 'FL-27' and cycle_race = 'Hispanic / Latino' and cycle_race_ethnicity != 'Cuban' then 'Other Hisp / Latino'
      when cd = 'NJ-09' and cycle_race_ethnicity = 'Puerto Rican' then 'Puerto Rican Hisp / Latino'
      when cd = 'NJ-09' and cycle_race_ethnicity = 'Dominican' then 'Dominican Hisp / Latino'
      when cd = 'NJ-09' and cycle_race = 'Hispanic / Latino' and cycle_race_ethnicity not in ('Dominican', 'Puerto Rican') then 'Other Hisp / Latino'
      when cd = 'AK-01' and cycle_race = 'Native' then 'AK Native / Native'
      else cycle_race end as cycle_race,
    case
      when cd in ('NC-01','NY-04','VA-07','IN-01','TN-05') and cycle_race in ('African American / Black') then 'African American / Black'
      when cd in ('NC-01','NY-04','VA-07','IN-01','TN-05') and cycle_race not in ('African American / Black','White') then 'Non-Black VOC'
      when cd = 'NY-03' and cycle_race in ('AANHPI') then 'AANHPI'
      when cd = 'NY-03' and cycle_race not in ('AANHPI','White') then 'Non-AANHPI VOC'
      when cd = 'NM-02' and cycle_race in ('Hispanic / Latino') then 'Hispanic / Latino'
      when cd = 'NM-02' and cycle_race not in ('Hispanic / Latino') then 'Non-Hispanic'
      when cd = 'AK-01' and cycle_race not in ('Native', 'White') then 'Non-White, Non-Native'
      else null end as cycle_race_custom,
      --must do an individual case when for non-white people for districts with other nons to prevent only counting people falling out of specific nons
    case
      when cycle_race not in ('White','Unknown') then 'Non-White'
      else null end as cycle_race_non_white,
    case
      when cd in ('NM-02', 'TX-34','CA-09','CA-22','CA-13','CA-21','CA-48')
      and cycle_race = 'Hispanic / Latino' and cycle_sex = 'Female' then 'Hisp / Latina Women'
      when cd in ('NM-02', 'TX-34','CA-09','CA-22','CA-13','CA-21','CA-48')
      and cycle_race = 'Hispanic / Latino' and cycle_sex = 'Male' then 'Hisp / Latino Men'
      else null end as cycle_race_gender,

    cycle_college_graduate_binary,

    case when cycle_college_graduate_race_binary in ('White College', 'White Non-College') then cycle_college_graduate_race_binary
    else null end as cycle_college_graduate_race_binary,
    case
      when cd in ('CA-13','CA-22','TX-28')
      and cycle_race = 'Hispanic / Latino' and cycle_college_graduate_binary = 'College' then 'Hispanic College'
      when cd in ('CA-13','CA-22','TX-28')
      and cycle_race = 'Hispanic / Latino' and cycle_college_graduate_binary = 'Non-College' then 'Hispanic Non-College'
      else null end as cycle_college_race,
    case
      when cd in ('TX-15')
      and cycle_race = 'Hispanic / Latino' and cycle_age_cat_simple = '18 to 39' then 'Hisp / Latino Under 40'
      when cd in ('TX-15')
      and cycle_race = 'Hispanic / Latino' and cycle_age_cat_simple in ('40 to 64','65 plus') then 'Hisp / Latino Over 40'
      else null end as cycle_race_age,
    cycle_age_cat_simple,
    cycle_media_market,
    weeks_to_eday
  from stg_electorate_composition
),

pivoted_demo as (
  select
    d.cycle_year,
    d.cd,
    unpivoted_demo.cat,
    unpivoted_demo.internal_cat,
    unpivoted_demo.demo,
    d.cycle_registered_voters,
    d.cycle_voted_voters,
    d.cycle_registered_voters_turnout,
    d.cycle_registered_voters_support,
    d.weeks_to_eday
    
  from demo d
  cross join unnest([
    struct('cycle_county_name' as internal_cat, 'County' as cat, d.cycle_county_name as demo),
    struct('cycle_custom_geo' as internal_cat, 'Custom Geography' as cat, d.cycle_custom_geo as demo),
    struct('cycle_party_reg' as internal_cat, 'Registered Partisanship' as cat, d.cycle_party_reg as demo),
    struct('cycle_party_modeled' as internal_cat, 'Modeled Partisanship' as cat, d.cycle_party_modeled as demo),
    struct('cycle_party_combined' as internal_cat, 'Combined Partisanship' as cat, d.cycle_party_combined as demo),
    struct('cycle_sex' as internal_cat, 'Sex' as cat, d.cycle_sex as demo),
    struct('cycle_race' as internal_cat, 'Race' as cat, d.cycle_race as demo),
    struct('cycle_race_custom' as internal_cat, 'Custom Race' as cat, d.cycle_race_custom as demo),
    struct('cycle_race_non_white' as internal_cat, 'Custom Race' as cat, d.cycle_race_non_white as demo),
    struct('cycle_race_gender' as internal_cat, 'Custom Race' as cat, d.cycle_race_gender as demo),
    struct('cycle_college_graduate_race_binary' as internal_cat, 'Custom Race' as cat, d.cycle_college_graduate_race_binary as demo),
    struct('cycle_college_race' as internal_cat, 'Custom Race' as cat, d.cycle_college_race as demo),
    struct('cycle_college_graduate_binary' as internal_cat, 'College' as cat, d.cycle_college_graduate_binary as demo),
    struct('cycle_race_age' as internal_cat, 'Custom Race' as cat, d.cycle_race_age as demo),
    struct('cycle_age_cat_simple' as internal_cat, 'Age' as cat, d.cycle_age_cat_simple as demo),
    struct('cycle_media_market' as internal_cat, 'Media Market' as cat, d.cycle_media_market as demo),

    --adding the 'All' category for toplines
    struct('cycle_all' as internal_cat,'All' as cat, 'All' as demo)
  ]) as unpivoted_demo
  where unpivoted_demo.demo is not null
),

aggregated_calculations as (
  select
    p.cycle_year,
    p.cd,
    p.cat,
    p.internal_cat,
    p.demo,
    safe_divide(sum(p.cycle_registered_voters_turnout),sum(p.cycle_registered_voters)) as avg_cycle_turnout_score,
    sum(p.cycle_voted_voters) as total_votes,
    sum(case when weeks_to_eday = '6+' then p.cycle_voted_voters else 0 end) as weeks_to_eday_6_count,
    sum(case when weeks_to_eday in ('6+','5') then p.cycle_voted_voters else 0 end) as weeks_to_eday_5_count,
    sum(case when weeks_to_eday in ('6+','5','4') then p.cycle_voted_voters else 0 end) as weeks_to_eday_4_count,
    sum(case when weeks_to_eday in ('6+','5','4','3') then p.cycle_voted_voters else 0 end) as weeks_to_eday_3_count,
    sum(case when weeks_to_eday in ('6+','5','4','3','2') then p.cycle_voted_voters else 0 end) as weeks_to_eday_2_count,
    sum(case when weeks_to_eday in ('6+','5','4','3','2','1') then p.cycle_voted_voters else 0 end) as weeks_to_eday_1_count,
  from pivoted_demo p
  group by 1, 2, 3, 4, 5
),

final as (
  select
    cycle_year,
    cd,
    cat,
    internal_cat,
    demo,
    avg_cycle_turnout_score,
    safe_divide(weeks_to_eday_6_count, total_votes) as weeks_to_eday_6,
    safe_divide(weeks_to_eday_5_count, total_votes) as weeks_to_eday_5,
    safe_divide(weeks_to_eday_4_count, total_votes) as weeks_to_eday_4,
    safe_divide(weeks_to_eday_3_count, total_votes) as weeks_to_eday_3,
    safe_divide(weeks_to_eday_2_count, total_votes) as weeks_to_eday_2,
    safe_divide(weeks_to_eday_1_count, total_votes) as weeks_to_eday_1,
    weeks_to_eday_6_count,
    weeks_to_eday_5_count,
    weeks_to_eday_4_count,
    weeks_to_eday_3_count,
    weeks_to_eday_2_count,
    weeks_to_eday_1_count
  from aggregated_calculations
)

select *
from final
order by
  cycle_year,
  cd,
  internal_cat,
  cat,
  demo

