{{
  config(
    materialized = 'table',
    )
}}

-- base cte, extracting and preparing columns from source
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
    cycle_registered_voters as cycle_registered,
    cycle_voted_voters as cycle_voted,
    cycle_registered_voters_turnout,
    cycle_registered_voters_support

  from {{ref('int_ptv__electorate_composition_scores')}}
),

demo as (
select
  cycle_year,
  cd,
  cycle_registered,
  cycle_voted,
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
    else 'N/A' end as cycle_race_custom,

  --must do an individual case when for non-white people for districts with other nons to prevent only counting people falling out of specific nons
  case
    when cycle_race not in ('White','Unknown') then 'Non-White'
    else 'N/A' end as cycle_race_non_white,
  case
    when cd in ('NM-02', 'TX-34','CA-09','CA-22','CA-13','CA-21','CA-48')
    and cycle_race = 'Hispanic / Latino' and cycle_sex = 'Female' then 'Hisp / Latina Women'
    when cd in ('NM-02', 'TX-34','CA-09','CA-22','CA-13','CA-21','CA-48')
    and cycle_race = 'Hispanic / Latino' and cycle_sex = 'Male' then 'Hisp / Latino Men'
    else 'N/A' end as cycle_race_gender,
  cycle_college_graduate_binary,
  case when cycle_college_graduate_race_binary in ('White College', 'White Non-College') then cycle_college_graduate_race_binary
  else 'N/A' end as cycle_college_graduate_race_binary,
  case
    when cd in ('CA-13','CA-22','TX-28')
    and cycle_race = 'Hispanic / Latino' and cycle_college_graduate_binary = 'College' then 'Hispanic College'
    when cd in ('CA-13','CA-22','TX-28')
    and cycle_race = 'Hispanic / Latino' and cycle_college_graduate_binary = 'Non-College' then 'Hispanic Non-College'
    else 'N/A' end as cycle_college_race,
  case
    when cd in ('TX-15')
    and cycle_race = 'Hispanic / Latino' and cycle_age_cat_simple = '18 to 39' then 'Hisp / Latino Under 40'
    when cd in ('TX-15')
    and cycle_race = 'Hispanic / Latino' and cycle_age_cat_simple in ('40 to 64','65 plus') then 'Hisp / Latino Over 40'
    else 'N/A' end as cycle_race_age,
  cycle_age_cat_simple,
  cycle_media_market
from stg_electorate_composition
),

pivoted_demo as (
select
  d.cycle_year,
  d.cd,
  unpivoted_demo.cat,
  unpivoted_demo.internal_cat,
  unpivoted_demo.demo,
  d.cycle_registered,
  d.cycle_voted,
  d.cycle_registered_voters_turnout,
  d.cycle_registered_voters_support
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
  struct('cycle_media_market' as internal_cat, 'Media Market' as cat, d.cycle_media_market as demo)
]) as unpivoted_demo
where unpivoted_demo.demo is not null
),

--finding estimated voted turnout total and estimated registered voters support total for each CD
cd_totals as (
select
  cycle_year,
  cd,
  'All' as cat,
  'cycle_all' as internal_cat,
  'All' as demo,
  sum(cycle_registered) as cycle_registered,
  sum(cycle_voted) as cycle_voted,
  sum(cycle_registered_voters_turnout) as cycle_registered_voters_turnout,
  sum(cycle_registered_voters_support) as cycle_registered_voters_support
from stg_electorate_composition 
group by 1,2,3,4,5
),

unioned as (
 select * from pivoted_demo
 union all
 select * from cd_totals
),

demo_totals as (
select
  u.cycle_year,
  u.cd,
  u.cat,
  u.internal_cat,
  u.demo,

  sum(u.cycle_registered) as cycle_registered,
  sum(u.cycle_voted) as cycle_voted,
  sum(u.cycle_registered_voters_turnout) as cycle_registered_voters_turnout,
  sum(u.cycle_registered_voters_support) as cycle_registered_voters_support,
  sum(sum(u.cycle_registered)) over (partition by cycle_year, cd, internal_cat) as cycle_registered_cd,
  sum(sum(u.cycle_voted)) over (partition by cycle_year, cd, internal_cat) as cycle_voted_cd,
  --for the goals calculations, we want to exclude 'Unknown' demo data to prevent skewing
  sum(case when demo != 'Unknown' 
      then sum(u.cycle_voted) else 0
      end) over (partition by cycle_year, cd, internal_cat) as cycle_voted_cd_goals,

  sum(sum(u.cycle_registered_voters_turnout)) over (partition by cycle_year, cd, internal_cat) as cycle_registered_voters_turnout_cd,
--for the goals calculations, we want to exclude 'Unknown' demo data to prevent skewing
  sum(case when demo != 'Unknown' 
        then sum(u.cycle_registered_voters_turnout) 
        else 0 
      end) over (partition by cycle_year, cd, internal_cat) as cycle_registered_voters_turnout_cd_goals
from unioned u
group by 1,2,3,4,5
),

demo_totals_vch_joined as (
 select
   dt.*,
   vch.twoway_ushouse
 from demo_totals dt
 left join {{ref('int_ptv__vch_demographics')}} vch
   using (cycle_year, cd, internal_cat, demo)
),

calculations_demo as (
select
  cycle_year,
  cd,
  cat,
  internal_cat,
  demo,
  cycle_registered,
  cycle_voted,
  safe_divide(cycle_voted, cycle_registered) as cycle_turnout_rate,
  twoway_ushouse as cycle_support_rate,
  safe_divide(cycle_registered, cycle_registered_cd) as cycle_registered_share_relative,

  case 
    when cycle_year = 2026 
    then safe_divide(cycle_registered_voters_turnout, cycle_registered_voters_turnout_cd)
    else safe_divide(cycle_voted, cycle_voted_cd) 
    end as cycle_voted_share_relative,

  --taking out 'Unknown' for goals calculations
  case 
    when cycle_year = 2026 
    then safe_divide(cycle_registered_voters_turnout, cycle_registered_voters_turnout_cd_goals)
    else safe_divide(cycle_voted, cycle_voted_cd_goals)
    end as cycle_voted_share_relative_goals,

  safe_divide(cycle_registered_voters_turnout, cycle_registered) as cycle_turnout_score_avg,
  safe_divide(cycle_registered_voters_support, cycle_registered) as cycle_support_score_avg
from demo_totals_vch_joined
),

--trendline turnout rate scenario calculations
--base to create the formula turnout_rate*current_demo_registered_count/current_cd_registered_count

trendline_helper as (
  select
    *,
    max(case when cycle_year = 2026 then cycle_registered else null end) over (partition by cd, internal_cat, demo) as _2026_registered,
    cycle_turnout_rate * max(case when cycle_year = 2026 and demo != 'Unknown' then cycle_registered else null end) over (partition by cd, internal_cat, demo) as _2026_registered_cycle_turnout,
  from calculations_demo
  order by 1,2,3,4
),

trendline as (
  select
    *,
    sum(_2026_registered_cycle_turnout) over (partition by cycle_year, cd, internal_cat) as _2026_registered_cycle_turnout_summed,
    safe_divide(_2026_registered_cycle_turnout, sum(_2026_registered_cycle_turnout) over (partition by cycle_year, cd, internal_cat)) as cycle_turnout_scenario
  from trendline_helper
),

final as (
 select
   c.cycle_year,
   c.cd,
   c.cat,
   c.internal_cat,
   c.demo,
   c.cycle_registered,
   c.cycle_voted,
   case
     when c.cycle_year = 2026 then c.cycle_turnout_score_avg
     else c.cycle_turnout_rate
     end as cycle_turnout_rate,
   case
     when c.cycle_year = 2026 then c.cycle_support_score_avg
     else c.cycle_support_rate
     end as cycle_support_rate,
   c.cycle_registered_share_relative,
   c.cycle_voted_share_relative,
   c.cycle_voted_share_relative_goals,
   c.cycle_turnout_score_avg,
   c.cycle_support_score_avg,
   t.cycle_turnout_scenario,
   t._2026_registered_cycle_turnout,
   t._2026_registered_cycle_turnout_summed

 from calculations_demo as c

  --change this name
  left join trendline t using (cycle_year, cd, internal_cat, demo)
)

select * from final
order by 1,2,3,4