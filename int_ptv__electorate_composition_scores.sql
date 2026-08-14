{{
  config(
    materialized = 'table',
    )
}}

with scores_rollup as (
  select * from {{ref('stg_electorate_composition_scores')}}
)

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
    cycle_college_graduate_bool,
    cycle_turnout_score_bool,
    cycle_party_score_bool,
    sum(final_product) as cycle_registered_voters,
    sum(case when cycle_voted then final_product else 0 end) as cycle_voted_voters,
    sum(case when cycle_turnout_score_bool then final_product else 0 end) as cycle_registered_voters_turnout,
    sum(case when cycle_party_score_bool then final_product else 0 end) as cycle_registered_voters_support,

  from scores_rollup 
  {{dbt_utils.group_by(18)}}
  order by 1,2,3,4