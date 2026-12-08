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
$premium=wp_insert_post(array('post_type'=>'page','post_status'=>'publish','post_title'=>'Backpack PREMIUM_SENTINEL','post_content'=>'PREMIUM_SENTINEL'));
$excluded=wp_insert_post(array('post_type'=>'post','post_status'=>'publish','post_title'=>'Backpack EXCLUDED_SENTINEL','post_content'=>'EXCLUDED_SENTINEL'));
$auto=wp_insert_post(array('post_type'=>'post','post_status'=>'publish','post_title'=>'Public backpack guide','post_content'=>'A public guide automatically found.'));
update_option('fa_test_premium',$premium,false);
$empty=fa_knowledge('test',0);
if(($empty['site']['name']??'')!=='Advisor integration test'||$empty['sources'])throw new RuntimeException('site identity without sources');
$markup=fa_html('<span style="color:red" onclick="alert(1)">Hello</span><script>alert(1)</script><img src="https://evil.example/track.png"><img src="https://advisor.example.test/image.png">','welcome');
if(strpos($markup,'onclick')!==false||strpos($markup,'<script')!==false||strpos($markup,'evil.example')!==false||strpos($markup,'advisor.example.test/image.png')===false)throw new RuntimeException('HTML sanitizer failed');
update_option('fa_pair',array('site_id'=>'11111111-1111-4111-8111-111111111111','secret'=>str_repeat('a',64)),false);
update_option('fa_engine_key','fae_'.str_repeat('k',43),false);
update_option('fa_settings',array_merge(fa_settings(),array('enabled'=>1,'name'=>'Test Paja','claim'=>'Test claim','color'=>'#1268b3','theme'=>'dark','sources'=>implode(',',array($public,$private,$locked,$premium,$excluded)),'source_mode'=>'public','exclude_sources'=>(string)$excluded,'scenarios'=>'Backpack: advise first.','welcome_html'=>'<p><strong>Ahoj!</strong></p>','header_html'=>'<span>Test header</span>','launcher_html'=>'<span style="color:red">Test launcher</span>')),false);
$older=wp_insert_post(array('post_type'=>'post','post_status'=>'publish','post_title'=>'Old unique telescope guide','post_content'=>'Older content, not the latest posts.','post_date'=>'2018-01-02 12:00:00','post_date_gmt'=>'2018-01-02 12:00:00'));
$knowledge=fa_knowledge('telescope',0);
if(!in_array('Old unique telescope guide',array_column($knowledge['sources'],'title'),true))throw new RuntimeException('old public source search failed');
$original=fa_settings();
update_option('fa_settings',array_merge($original,array('scenarios'=>'Vandr, kempování: poraď stručně. | hledat: telescope, backpack')),false);
$knowledge=fa_knowledge('Ahoj Pájo, chtěl bych na vandr s klukama',0);
if(!in_array('Old unique telescope guide',array_column($knowledge['sources'],'title'),true))throw new RuntimeException('scenario search alias failed');
update_option('fa_settings',$original,false);
$test_items=array();
for($i=0;$i<12;$i++)$test_items[]=array('score'=>50-$i,'data'=>array('type'=>'post','title'=>'Article '.$i));
for($i=0;$i<6;$i++)$test_items[]=array('score'=>10-$i,'data'=>array('type'=>'product','title'=>'Product '.$i));
$balanced=fa_balanced_sources($test_items,8);
if(array_count_values(array_column($balanced,'type'))!==array('product'=>4,'post'=>4))throw new RuntimeException('balanced source ranking failed');

$need=fa_context_search('Potřebuji někomu předat práci na sociálních sítích.',array(),'Test Paja','');
if(!$need['catalog']||!in_array('socia',$need['query'],true)||!in_array('sit',$need['query'],true))throw new RuntimeException('service need retrieval failed');
$follow=fa_context_search('Vím co dělám, jen potřebuji někoho, kdo prostě bude dělat sítě.',array(array('role'=>'user','content'=>'Potřebuji někomu předat práci na sociálních sítích.')),'Test Paja','');
if(!$follow['catalog']||!in_array('socia',$follow['query'],true)||!in_array('sit',$follow['query'],true))throw new RuntimeException('service continuation retrieval failed');
if(fa_match_score('Akvizice přes obsah a sociální sítě',$follow['words'],4)<=fa_match_score('Strategie firmy a práce specialisty',$follow['words'],4))throw new RuntimeException('service ranking failed');
$other=fa_context_search('Kde je nejbližší plavecký bazén?',array(array('role'=>'user','content'=>'Potřebuji někomu předat práci na sociálních sítích.')),'Test Paja','');
if(in_array('socia',$other['query'],true))throw new RuntimeException('unrelated topic inherited');
$prioritized=fa_balanced_sources($test_items,8,true);
if(array_count_values(array_column($prioritized,'type'))!==array('product'=>5,'post'=>3))throw new RuntimeException('catalogue choice priority failed');

// Real WP search with a minimal WooCommerce product adapter, no paid requests.
if(!function_exists('wc_get_product')){
    register_post_type('product',array('public'=>true,'show_ui'=>true,'publicly_queryable'=>true));
    register_taxonomy('product_cat','product',array('public'=>true));
    class FA_Test_Product{
        public function is_visible(){return true;}
        public function is_in_stock(){return true;}
        public function get_price_html(){return '1000 Kč';}
        public function get_attributes(){return array();}
        public function get_sku(){return '';}
    }
    function wc_get_product($id){return new FA_Test_Product();}
    $social1=wp_insert_post(array('post_type'=>'product','post_status'=>'publish','post_title'=>'Copywriter a obsahový specialista','post_content'=>'Pravidelná příprava příspěvků pro sociální sítě.'));
    $social2=wp_insert_post(array('post_type'=>'product','post_status'=>'publish','post_title'=>'Akvizice přes obsah a sociální sítě','post_content'=>'Tvorba obsahu a správa sociálních sítí.'));
    $secret=wp_insert_post(array('post_type'=>'product','post_status'=>'private','post_title'=>'Sociální sítě SECRET_PRODUCT','post_content'=>'SECRET_PRODUCT'));
    $result=fa_knowledge('Vím co dělám, jen potřebuji někoho, kdo prostě bude dělat sítě.',0,array(array('role'=>'user','content'=>'Potřebuji někomu předat práci na sociálních sítích.')));
    $products=array_values(array_filter($result['sources'],function($x){return $x['type']==='product';}));
    $product_ids=array_column($products,'source_id');
    if(!in_array((string)$social1,$product_ids,true)||!in_array((string)$social2,$product_ids,true)||strpos(wp_json_encode($result),'SECRET_PRODUCT')!==false)throw new RuntimeException('actual service catalogue search or ACL failed');
    if($result['sources'][0]['type']!=='product'||empty($products[0]['url'])||empty($products[0]['price']))throw new RuntimeException('service product evidence incomplete');
}
$default_button=do_shortcode('[fresh_advisor_button label="Najít cestu"]');
if(strpos($default_button,'data-fresh-advisor-open')===false||strpos($default_button,'Najít cestu')===false||strpos($default_button,'type="button"')===false)throw new RuntimeException('shortcode default failed');
$original=fa_settings();
update_option('fa_settings',array_merge($original,array('shortcode_html'=>'<span onclick="alert(1)" style="border-radius:30px">Poraď mi</span><a href="https://evil.example/">bad</a><img src="https://evil.example/track.jpg">')),false);
$custom=do_shortcode('[fresh_advisor_button]');
if(strpos($custom,'Poraď mi')===false||strpos($custom,'onclick')!==false||strpos($custom,'<a ')!==false||strpos($custom,'evil.example')!==false)throw new RuntimeException('shortcode custom sanitizer failed');
update_option('fa_settings',array_merge($original,array('enabled'=>0)),false);
if(do_shortcode('[fresh_advisor_button]')!=='')throw new RuntimeException('disabled shortcode should be empty');
update_option('fa_settings',$original,false);
$history=array();
for($i=0;$i<65;$i++)$history[]=array('id'=>wp_generate_uuid4(),'role'=>$i%2===0?'user':'assistant','content'=>$i===0?'Původní cíl: dárky pro rodiče.':str_repeat('č',200));
$context=fa_history_context($history);
if(count($context)<=10||$context[0]['id']!==$history[0]['id']||end($context)['id']!==end($history)['id']||strlen(wp_json_encode($context))>45000)throw new RuntimeException('bounded conversation evidence failed');
$uid=get_user_by('login','advisoradmin')->ID;
$expiry=time()+3600;$token=WP_Session_Tokens::get_instance($uid)->create($expiry);
$cookies=array(LOGGED_IN_COOKIE=>wp_generate_auth_cookie($uid,$expiry,'logged_in',$token),SECURE_AUTH_COOKIE=>wp_generate_auth_cookie($uid,$expiry,'secure_auth',$token));
file_put_contents($argv[2],json_encode(array('cookies'=>$cookies,'page'=>$public)));
echo "WP plugin installed; table and fixture OK\n";
