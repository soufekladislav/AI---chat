<?php
// CI fixture only, NOT distributed in the plugin. Never contact production.
if(!class_exists('ARC_Premium')){class ARC_Premium{public static function is_child(int $id): bool{return $id===(int)get_option('fa_test_premium');}}}
add_filter('pre_http_request',function($pre,$args,$url){
    if(strpos($url,'https://chat.freshcrackers.cz/v2/advisor/')!==0)return new WP_Error('test_offline','CI prohibits external HTTP.');
    $payload=json_decode($args['body']??'',true);
    if(($args['headers']['X-Fresh-Advisor-Secret']??'')!==str_repeat('a',64)||($payload['site_id']??'')!=='11111111-1111-4111-8111-111111111111')return new WP_Error('test_auth','Missing test binding');
    // Test header is recognized only inside this CI-only HTTP mock.
    if(substr($url,-7)==='/status'){
        $mode=$_SERVER['HTTP_X_FA_TEST_STATUS']??'';
        if($mode==='transport')return new WP_Error('test_offline','Simulated restart');
        if($mode==='invalid')return array('headers'=>array(),'body'=>'<html>restarting</html>','response'=>array('code'=>200,'message'=>'OK'),'cookies'=>array(),'filename'=>null);
        if(in_array($mode,array('503','403'),true))return array('headers'=>array(),'body'=>json_encode(array('ok'=>false)),'response'=>array('code'=>(int)$mode,'message'=>'Test'),'cookies'=>array(),'filename'=>null);
    }
    $response=array('ok'=>true,'version'=>'0.5.0');
    if(substr($url,-4)==='/run'){
        $knowledge=json_encode($payload['knowledge']);
        if(($payload['engine_key']??'')!=='fae_'.str_repeat('k',43)||strpos($knowledge,'Public backpack')===false||strpos($knowledge,'PRIVATE_SENTINEL')!==false||strpos($knowledge,'LOCKED_SENTINEL')!==false||strpos($knowledge,'PREMIUM_SENTINEL')!==false||strpos($knowledge,'EXCLUDED_SENTINEL')!==false||strpos($knowledge,'Public backpack guide')===false||strpos($knowledge,'Advisor integration test')===false||($payload['advisor']['scenarios']??'')!=='Backpack: advise first.')return new WP_Error('test_scope','Wrong key or knowledge scope');
        $response['reply']='Verified test answer';
        $response['run_id']='test-run';
        $row=$payload['knowledge']['sources'][0];
        $response['cards']=array(array('type'=>$row['type'],'title'=>$row['title'],'url'=>$row['url'],'source_origin'=>'https://advisor.example.test','image'=>'','excerpt'=>'Public source'));
    }
    return array('headers'=>array(),'body'=>json_encode($response),'response'=>array('code'=>200,'message'=>'OK'),'cookies'=>array(),'filename'=>null);
},10,3);
