// Entry point for all Node checks (CI and tests/run_all.sh): syntax of every viewer module, then the unit tests.
const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const web=path.join(__dirname,'../web');
for(const file of fs.readdirSync(web).filter(f=>f.endsWith('.js')))execFileSync(process.execPath,['--check',path.join(web,file)],{stdio:'inherit'});
for(const test of ['test_line_routing','test_lineage','test_i18n','test_language_url','test_family_layout','test_family_layout_fuzz','test_card_view','test_branch_colors','test_generation_scale','test_display_preferences','test_dates','test_contracts','test_layout_golden','test_data_source','test_family_source','test_story_write','test_story_comments','test_story_likes','test_story_photos','test_stories_tab','test_guest_view','test_details_write'])require('./'+test+'.cjs');
