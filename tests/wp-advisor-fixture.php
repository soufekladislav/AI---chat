<?php
// Only executed inside a disposable CI WordPress install.
if(PHP_SAPI!=='cli')exit(1);
$root=$argv[1];
define('WP_INSTALLING',true);
require $root.'/wp-load.php';
require_once ABSPATH.'wp-admin/includes/upgrade.php';
require_once ABSPATH.'wp-admin/includes/plugin.php';
add_filter('pre_wp_mail','__return_true');
wp_install('Advisor integration test','advisoradmin','test@example.invalid',false,'','Test-only-password-12345');
$result=activate_plugin('fresh-advisor/fresh-advisor.php');
if(is_wp_error($result))throw new RuntimeException($result->get_error_message());
global $wpdb;
if($wpdb->get_var("SHOW TABLES LIKE '".fa_table()."'")!==fa_table())throw new RuntimeException('plugin table missing');
$public=wp_insert_post(array('post_type'=>'post','post_status'=>'publish','post_title'=>'Public backpack','post_content'=>'Public backpack source.'));
$private=wp_insert_post(array('post_type'=>'post','post_status'=>'private','post_title'=>'Backpack PRIVATE_SENTINEL','post_content'=>'PRIVATE_SENTINEL'));
$locked=wp_insert_post(array('post_type'=>'post','post_status'=>'publish','post_password'=>'test','post_title'=>'Backpack LOCKED_SENTINEL','post_content'=>'LOCKED_SENTINEL'));
update_option('fa_pair',array('site_id'=>'11111111-1111-4111-8111-111111111111','secret'=>str_repeat('a',64)),false);
update_option('fa_engine_key','fae_'.str_repeat('k',43),false);
update_option('fa_settings',array_merge(fa_settings(),array('enabled'=>1,'name'=>'Test Paja','claim'=>'Test claim','color'=>'#1268b3','sources'=>implode(',',array($public,$private,$locked)))),false);
$uid=get_user_by('login','advisoradmin')->ID;
$expiry=time()+3600;$token=WP_Session_Tokens::get_instance($uid)->create($expiry);
$cookies=array(LOGGED_IN_COOKIE=>wp_generate_auth_cookie($uid,$expiry,'logged_in',$token),SECURE_AUTH_COOKIE=>wp_generate_auth_cookie($uid,$expiry,'secure_auth',$token));
file_put_contents($argv[2],json_encode(array('cookies'=>$cookies,'page'=>$public)));
echo "WP plugin installed; table and fixture OK\n";
