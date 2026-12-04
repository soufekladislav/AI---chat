<?php
defined('ABSPATH') || exit;
define('FA_UPDATE_URL','https://www.freshcrackers.cz/wp-content/uploads/fresh-crackers/fresh-advisor/update.json');
define('FA_PACKAGE_URL','https://www.freshcrackers.cz/wp-content/uploads/fresh-crackers/fresh-advisor/fresh-advisor.zip');
function fa_update_manifest(){
    $cached=get_transient('fa_update_manifest');if(is_array($cached))return $cached;
    $response=wp_safe_remote_get(FA_UPDATE_URL,array('timeout'=>10,'redirection'=>0,'sslverify'=>true,'limit_response_size'=>16000));
    if(is_wp_error($response)||wp_remote_retrieve_response_code($response)!==200)return false;
    $data=json_decode(wp_remote_retrieve_body($response),true);
    if(!is_array($data)||!preg_match('/^\d+\.\d+\.\d+$/D',$data['version']??'')||($data['download_url']??'')!==FA_PACKAGE_URL||!preg_match('/^[a-f0-9]{64}$/D',$data['sha256']??''))return false;
    set_transient('fa_update_manifest',$data,15*MINUTE_IN_SECONDS);return $data;
}
add_filter('update_plugins_www.freshcrackers.cz',function($update,$plugin_data,$plugin_file){
    if($plugin_file!==plugin_basename(FA_FILE))return $update;
    $manifest=fa_update_manifest();if(!$manifest||version_compare($manifest['version'],FA_VERSION,'<='))return false;
    return array('id'=>FA_UPDATE_URL,'slug'=>'fresh-advisor','version'=>$manifest['version'],'url'=>'https://www.freshcrackers.cz/','package'=>FA_PACKAGE_URL,'requires'=>'6.2','requires_php'=>'7.4');
},10,3);
add_filter('upgrader_pre_download',function($reply,$package,$upgrader,$extra){
    $plugin=plugin_basename(FA_FILE);
    $ours=$package===FA_PACKAGE_URL||($extra['plugin']??'')===$plugin||in_array($plugin,(array)($extra['plugins']??array()),true);
    if(!$ours)return $reply;
    if($package!==FA_PACKAGE_URL)return new WP_Error('fa_package','Neplatný aktualizační balíček Fresh Advisor.');
    delete_transient('fa_update_manifest');$manifest=fa_update_manifest();
    if(!$manifest)return new WP_Error('fa_manifest','Nelze ověřit aktualizační manifest Fresh Advisor.');
    $tmp=download_url($package,30);if(is_wp_error($tmp))return $tmp;
    if(!hash_equals($manifest['sha256'],hash_file('sha256',$tmp))){@unlink($tmp);return new WP_Error('fa_sha','Kontrolní součet Fresh Advisor nesouhlasí.');}
    return $tmp;
},10,4);
