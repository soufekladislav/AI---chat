<?php
/**
 * Plugin Name: Fresh Advisor
 * Description: Webový AI poradce propojený s Fresh Chat a Fresh AI Engine.
 * Version: 0.1.0
 * Author: Fresh Crackers
 * Author URI: https://www.freshcrackers.cz/
 * Plugin URI: https://www.freshcrackers.cz/
 * Update URI: https://www.freshcrackers.cz/
 *
 * Fresh Console: yes
 * Fresh Admin Slug: fresh-advisor
 * Fresh Icon: dashicons-format-chat
 * Fresh Description: AI poradce, komunikace a obchod
 * Fresh Tabs: Nastavení|admin.php?page=fresh-advisor
 *
 * Requires at least: 6.2
 * Requires PHP: 7.4
 */
defined('ABSPATH') || exit;
define('FA_VERSION','0.1.0');
define('FA_FILE',__FILE__);
define('FA_CHAT','https://chat.freshcrackers.cz');
require_once __DIR__.'/updater.php';
function fa_table(){global $wpdb;return $wpdb->prefix.'fresh_advisor_threads';}
function fa_activate(){
    global $wpdb;
    require_once ABSPATH.'wp-admin/includes/upgrade.php';
    $table=fa_table();$charset=$wpdb->get_charset_collate();
    dbDelta("CREATE TABLE $table (
        id char(36) NOT NULL,
        owner char(64) NOT NULL,
        kind varchar(10) NOT NULL,
        title varchar(190) NOT NULL,
        messages longtext NOT NULL,
        archived tinyint NOT NULL DEFAULT 0,
        pending char(36) DEFAULT NULL,
        created_at datetime NOT NULL,
        updated_at datetime NOT NULL,
        PRIMARY KEY  (id),
        KEY owner_idx (owner,updated_at),
        KEY guest_cleanup (kind,updated_at)
    ) ENGINE=InnoDB $charset;");
    if(!get_option('fa_installation_id'))add_option('fa_installation_id',wp_generate_uuid4(),'','no');
    if(!wp_next_scheduled('fa_cleanup'))wp_schedule_event(time()+3600,'hourly','fa_cleanup');
}
register_activation_hook(__FILE__,'fa_activate');
register_deactivation_hook(__FILE__,function(){wp_clear_scheduled_hook('fa_cleanup');});
add_action('fa_cleanup',function(){
    global $wpdb;
    $table=fa_table();
    // If a PHP process died during a paid call, mark its receipt unknown before unlocking.
    $rows=$wpdb->get_results("SELECT id,pending,messages FROM $table WHERE pending IS NOT NULL AND updated_at < UTC_TIMESTAMP()-INTERVAL 15 MINUTE LIMIT 100",ARRAY_A);
    foreach($rows as $row){
        $messages=fa_messages($row);
        foreach($messages as &$m)if(($m['id']??'')===$row['pending'])$m['request_state']='unknown';
        unset($m);
        $wpdb->update($table,array('messages'=>wp_json_encode($messages),'pending'=>null),array('id'=>$row['id'],'pending'=>$row['pending']));
    }
    $wpdb->query("DELETE FROM $table WHERE kind='guest' AND updated_at < UTC_TIMESTAMP()-INTERVAL 1 DAY AND pending IS NULL");

});
function fa_origin(){
    $p=wp_parse_url(home_url('/'));
    if(!is_array($p)||($p['scheme']??'')!=='https'||empty($p['host'])||isset($p['port']))return '';
    return 'https://'.strtolower($p['host']);
}
function fa_settings(){return wp_parse_args(get_option('fa_settings',array()),array('name'=>'Fresh Advisor','claim'=>'','greeting'=>'S čím ti mohu pomoci?','tone'=>'Přátelský, věcný a užitečný poradce.','instruction'=>'','color'=>'#587900','avatar'=>0,'sources'=>'','width'=>460,'position'=>'right','enabled'=>0));}
function fa_pair(){return (array)get_option('fa_pair',array());}
function fa_engine_key(){return defined('FRESH_ADVISOR_ENGINE_KEY')?(string)FRESH_ADVISOR_ENGINE_KEY:(string)get_option('fa_engine_key','');}
function fa_remote($path,$payload,$secret,$timeout=15){
    // No browser-provided endpoints. API key and service secret never enter JS.
    $response=wp_remote_post(FA_CHAT.$path,array('timeout'=>$timeout,'redirection'=>0,'sslverify'=>true,'headers'=>array('Content-Type'=>'application/json','X-Fresh-Advisor-Secret'=>$secret),'body'=>wp_json_encode($payload)));
    if(is_wp_error($response))return array('status'=>503,'data'=>array('ok'=>false,'error'=>'Fresh Chat není dostupný. Výsledek nemusí být potvrzen.'));
    $status=wp_remote_retrieve_response_code($response);
    $data=json_decode(wp_remote_retrieve_body($response),true);
    return array('status'=>$status,'data'=>is_array($data)?$data:array('ok'=>false,'error'=>'Neplatná odpověď Fresh Chatu.'));
}
function fa_site_payload(){ $p=fa_pair();return array('site_id'=>$p['site_id']??'','installation_id'=>get_option('fa_installation_id',''),'origin'=>fa_origin()); }
function fa_connected(){
    $p=fa_pair();return !empty($p['site_id'])&&!empty($p['secret'])&&fa_origin()&&fa_engine_key();
}
function fa_safe_text($value,$length){return mb_substr(sanitize_textarea_field(is_string($value)?$value:''),0,$length,'UTF-8');}
add_action('admin_menu',function(){add_menu_page('Fresh Advisor','Fresh Advisor','manage_options','fresh-advisor','fa_admin','dashicons-format-chat');});
function fa_admin(){
    if(!current_user_can('manage_options'))return;
    if(!extension_loaded('mbstring')){echo '<div class="notice notice-error"><p>Fresh Advisor vyžaduje rozšíření PHP mbstring.</p></div>';return;}
    $notice='';
    if($_SERVER['REQUEST_METHOD']==='POST'){
        check_admin_referer('fa_admin');
        $action=sanitize_key($_POST['fa_action']??'');
        if($action==='pair'){
            $id=sanitize_text_field(wp_unslash($_POST['site_id']??''));
            $code=sanitize_text_field(wp_unslash($_POST['pair_code']??''));
            $key=defined('FRESH_ADVISOR_ENGINE_KEY')?fa_engine_key():sanitize_text_field(wp_unslash($_POST['engine_key']??''));
            if(!$key)$key=fa_engine_key();
            if(!fa_origin()||!fa_uuid($id)||!preg_match('/^fae_[A-Za-z0-9_-]{43}$/D',$key)){
                $notice='Zkontroluj HTTPS, ID webu a zákaznický API klíč Engine.';
            }else{
                $secret=bin2hex(random_bytes(32));
                $result=fa_remote('/v2/advisor/pair',array('site_id'=>$id,'origin'=>fa_origin(),'installation_id'=>get_option('fa_installation_id'),'pair_code'=>$code,'engine_key'=>$key),$secret,20);
                if(!empty($result['data']['ok'])){
                    update_option('fa_pair',array('site_id'=>$id,'secret'=>$secret),false);
                    if(!defined('FRESH_ADVISOR_ENGINE_KEY'))update_option('fa_engine_key',$key,false);
                    $notice='Web byl připojen. Nyní nastav a zapni poradce.';
                }else $notice=$result['data']['error']??'Párování selhalo.';
            }
        }elseif($action==='save'){
            $old=fa_settings();$new=array();
            foreach(array('name'=>80,'claim'=>120,'greeting'=>160,'tone'=>600,'instruction'=>1500) as $k=>$n)$new[$k]=fa_safe_text(wp_unslash($_POST[$k]??''),$n);
            if(!$new['name'])$new['name']='Fresh Advisor';
            $new['color']=sanitize_hex_color(wp_unslash($_POST['color']??''))?:'#587900';
            $new['avatar']=absint($_POST['avatar']??0);
            $new['width']=max(360,min(640,absint($_POST['width']??460)));
            $new['position']=($_POST['position']??'')==='left'?'left':'right';
            $ids=array_values(array_unique(array_filter(array_map('absint',preg_split('/[\s,;]+/',wp_unslash($_POST['sources']??''))))));
            $new['sources']=implode(',',array_slice($ids,0,250));
            $new['enabled']=!empty($_POST['enabled'])&&fa_connected()?1:0;
            update_option('fa_settings',$new,false);
            $notice='Nastavení uloženo.';
        }
    }
    $s=fa_settings();$p=fa_pair();wp_enqueue_media();
    ?>
    <div class="wrap"><h1>Fresh Advisor <?php echo esc_html(FA_VERSION); ?></h1>
    <?php if($notice):?><div class="notice notice-info"><p><?php echo esc_html($notice);?></p></div><?php endif;?>
    <h2>Připojení</h2><p>Web: <?php echo esc_html(fa_origin());?> · <?php echo fa_connected()?'Nastavené připojení':'Nepřipojeno';?></p>
    <p>V <a href="<?php echo esc_url(FA_CHAT.'/admin/advisors');?>" target="_blank" rel="noopener">superadministraci Fresh Chatu</a> vytvoř jednorázový kód pro tento přesný origin. Použij samostatný zákaznický API konektor z <a href="https://aiengine.freshcrackers.cz/account/connectors" target="_blank" rel="noopener">AI Engine</a>.</p>
    <form method="post"><?php wp_nonce_field('fa_admin');?><input type="hidden" name="fa_action" value="pair">
    <table class="form-table"><tr><th><label for="fa-site">ID webu</label></th><td><input id="fa-site" name="site_id" class="regular-text" value="<?php echo esc_attr($p['site_id']??'');?>" required></td></tr>
    <tr><th>Párovací kód</th><td><input name="pair_code" type="password" autocomplete="off" required></td></tr>
    <tr><th>Engine API klíč</th><td><input name="engine_key" type="password" class="regular-text" autocomplete="new-password" placeholder="fae_… (prázdné ponechá stávající)"><p class="description">Klíč nikdy neposíláme do prohlížeče. Lze definovat FRESH_ADVISOR_ENGINE_KEY ve wp-config.php.</p></td></tr></table>
    <?php submit_button('Připojit web');?></form>
    <hr><h2>Branding a inteligence</h2><form method="post"><?php wp_nonce_field('fa_admin');?><input type="hidden" name="fa_action" value="save">
    <table class="form-table">
    <?php foreach(array('name'=>'Jméno poradce','claim'=>'Claim','greeting'=>'Uvítání','tone'=>'Tón komunikace','instruction'=>'Obchodní zadání') as $k=>$label):?>
    <tr><th><label for="fa-<?php echo esc_attr($k);?>"><?php echo esc_html($label);?></label></th><td><textarea class="large-text" rows="<?php echo in_array($k,array('tone','instruction'),true)?4:2;?>" id="fa-<?php echo esc_attr($k);?>" name="<?php echo esc_attr($k);?>"><?php echo esc_textarea($s[$k]);?></textarea></td></tr>
    <?php endforeach;?>
    <tr><th>Barva</th><td><input type="color" name="color" value="<?php echo esc_attr($s['color']);?>"></td></tr>
    <tr><th>Umístění okna</th><td><select name="position"><option value="right" <?php selected($s['position'],'right');?>>Vpravo</option><option value="left" <?php selected($s['position'],'left');?>>Vlevo</option></select> · šířka <input type="number" min="360" max="640" name="width" value="<?php echo esc_attr($s['width']);?>"> px</td></tr>
    <tr><th>Avatar</th><td><input type="number" id="fa-avatar" name="avatar" min="0" value="<?php echo esc_attr($s['avatar']);?>"><button type="button" class="button" id="fa-media">Vybrat z médií</button><p class="description">ID obrázku z knihovny médií; 0 = výchozí logo.</p></td></tr>
    <tr><th>Veřejné znalosti</th><td><textarea name="sources" rows="4" class="large-text" placeholder="123, 456, 789"><?php echo esc_textarea($s['sources']);?></textarea><p class="description">Pilot: ID veřejných stránek, článků a produktů, které smí poradce používat. Max. 250. Nevkládej chráněný, Premium ani osobní obsah. Používají se pouze publikované položky bez hesla; ruční výběr je záměrný.</p></td></tr>
    <tr><th>Aktivace</th><td><label><input name="enabled" type="checkbox" value="1" <?php checked($s['enabled'],1);?>> Zobrazovat plovoucího poradce na webu</label><p class="description">Provozní limity nastav v superadministraci Chatu. Pilot je textový. Hosté: dočasná historie; přihlášení: historie v účtu tohoto webu.</p></td></tr></table>
    <?php submit_button('Uložit nastavení');?></form></div>
    <script>document.getElementById('fa-media').addEventListener('click',function(){const picker=wp.media({title:'Avatar poradce',library:{type:'image'},multiple:false});picker.on('select',function(){document.getElementById('fa-avatar').value=picker.state().get('selection').first().get('id');});picker.open();});</script>
    <?php
}
function fa_uuid($id){return is_string($id)&&preg_match('/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/D',$id);}
function fa_url($url){
    if(!is_string($url)||strpos($url,fa_origin().'/')!==0)return '';
    return esc_url_raw($url,array('https'));
}
function fa_brand(){
    $s=fa_settings();$avatar=$s['avatar']?wp_get_attachment_image_url($s['avatar'],'thumbnail'):'';
    return array('name'=>$s['name'],'claim'=>$s['claim'],'color'=>$s['color'],'avatar'=>fa_url($avatar));
}
function fa_persona(){ $s=fa_settings();return array('assistant_name'=>$s['name'],'avatar_key'=>'partak','greeting'=>$s['greeting']); }
function fa_guest($create=false){
    $raw=$_COOKIE['fresh_advisor_guest']??'';
    if(!is_string($raw)||!preg_match('/^[a-f0-9]{64}$/D',$raw)){
        if(!$create)return null;
        $raw=bin2hex(random_bytes(32));
        setcookie('fresh_advisor_guest',$raw,array('expires'=>time()+86400,'path'=>'/','secure'=>true,'httponly'=>true,'samesite'=>'Lax'));
    }
    return array('kind'=>'guest','hash'=>hash_hmac('sha256','guest:'.$raw,wp_salt('auth')));
}
function fa_actor($create=false){
    if(is_user_logged_in())return array('kind'=>'member','hash'=>hash_hmac('sha256','member:'.get_current_user_id(),wp_salt('auth')));
    return fa_guest($create);
}
function fa_guest_count(){
    global $wpdb;$guest=fa_guest(false);if(!$guest)return 0;
    return (int)$wpdb->get_var($wpdb->prepare("SELECT COUNT(*) FROM ".fa_table()." WHERE owner=%s AND kind='guest' AND updated_at>=UTC_TIMESTAMP()-INTERVAL 1 DAY",$guest['hash']));
}
function fa_login_url(){
    $url=function_exists('wc_get_page_permalink')?wc_get_page_permalink('myaccount'):wp_login_url(home_url('/'));
    return fa_url($url)?:fa_url(wp_login_url(home_url('/')));
}
function fa_knowledge($message,$page_id){
    $s=fa_settings();$ids=array_slice(array_filter(array_map('absint',explode(',',$s['sources']))),0,250);
    $items=array();$page=null;
    if(!$ids)return array('page'=>null,'sources'=>array(),'note'=>'Web neposkytl veřejné znalosti.');
    // Explicit, owner-selected public IDs; no user-specific or Premium data.
    $posts=get_posts(array('post__in'=>$ids,'post_type'=>array('post','page','product'),'post_status'=>'publish','has_password'=>false,'numberposts'=>250,'suppress_filters'=>false));
    $words=preg_split('/[^\p{L}\p{N}]+/u',mb_strtolower($message),-1,PREG_SPLIT_NO_EMPTY);
    foreach($posts as $post){
        if(!in_array((int)$post->ID,$ids,true)||$post->post_status!=='publish'||$post->post_password||!is_post_publicly_viewable($post))continue;
        $url=fa_url(get_permalink($post));if(!$url)continue;
        $title=fa_safe_text($post->post_title,180);
        $excerpt=mb_substr(wp_strip_all_tags(strip_shortcodes($post->post_excerpt?:$post->post_content)),0,650);
        $row=array('title'=>$title,'url'=>$url,'type'=>$post->post_type,'excerpt'=>$excerpt);
        if($post->post_type==='product'){
            if(!function_exists('wc_get_product'))continue;
            $product=wc_get_product($post->ID);if(!$product||!$product->is_visible())continue;
            $row['price']=fa_safe_text(html_entity_decode(wp_strip_all_tags($product->get_price_html())),120);
            $row['in_stock']=$product->is_in_stock();
        }
        if((int)$post->ID===$page_id)$page=$row;
        $score=0;$hay=mb_strtolower($title.' '.$excerpt);
        foreach(array_slice(array_unique($words),0,25) as $word)if(mb_strlen($word)>=3&&mb_strpos($hay,$word)!==false)$score++;
        if($score)$items[]=array('score'=>$score,'data'=>$row);
    }
    usort($items,function($a,$b){return $b['score']<=>$a['score'];});
    return array('page'=>$page,'sources'=>array_map(function($x){return $x['data'];},array_slice($items,0,5)),'note'=>'Pouze vybrané veřejné zdroje, aktuální při dotazu.');
}
function fa_fail($message,$status=400){wp_send_json(array('ok'=>false,'error'=>$message),$status);}
function fa_ok($data=array()){wp_send_json(array_merge(array('ok'=>true),$data));}
function fa_get_thread($id,$actor,$lock=false){
    global $wpdb;
    return $wpdb->get_row($wpdb->prepare("SELECT * FROM ".fa_table()." WHERE id=%s AND owner=%s AND (kind='member' OR updated_at>=UTC_TIMESTAMP()-INTERVAL 1 DAY)".($lock?" FOR UPDATE":""),$id,$actor['hash']),ARRAY_A);
}
function fa_messages($row){$data=json_decode($row['messages'],true);return is_array($data)?$data:array();}
function fa_rpc(){
    global $wpdb;
    nocache_headers();
    if($_SERVER['REQUEST_METHOD']!=='POST'||!fa_origin()||($_SERVER['HTTP_ORIGIN']??'')!==fa_origin())fa_fail('Nepovolený původ.',403);
    if(!fa_settings()['enabled']||!fa_connected()||!extension_loaded('mbstring'))fa_fail('Poradce není aktivní.',403);
    if((int)($_SERVER['CONTENT_LENGTH']??0)>70000)fa_fail('Příliš velký požadavek.',413);
    $input=json_decode(file_get_contents('php://input'),true);
    if(!is_array($input))fa_fail('Neplatný požadavek.');
    $op=$input['op']??'';$actor=fa_actor($op==='init');
    if(!$actor)fa_fail('Relace vypršela.',401);
    if($op==='init'){
        $remote=fa_remote('/v2/advisor/status',fa_site_payload(),fa_pair()['secret']);
        if(empty($remote['data']['ok']))fa_fail('Web není připojen.',403);
        fa_ok(array('config'=>array('persona'=>fa_persona(),'brand'=>fa_brand(),'guest'=>$actor['kind']==='guest','canClaimGuest'=>$actor['kind']==='member'&&fa_guest_count()>0,'loginUrl'=>fa_login_url(),'displayName'=>'','draftNamespace'=>hash('sha256',fa_pair()['site_id'].':'.$actor['hash']),'context'=>array('module_label'=>'Poradce webu')),'actor'=>$actor['hash']));
    }
    if($op!=='api'||!is_string($input['actor']??null)||!hash_equals($actor['hash'],$input['actor']))fa_fail('Identita se změnila. Otevři chat znovu.',403);
    $path=$input['path']??'';$method=$input['method']??'';$data=is_array($input['body']??null)?$input['body']:array();
    if(!is_string($path)||strlen($path)>400)fa_fail('Neplatné API.');
    $parsed=wp_parse_url($path);$route=$parsed['path']??'';
    if($route==='/api/status'||$route==='/api/context'){
        if($method!=='GET')fa_fail('Neplatná metoda.',405);
        $remote=fa_remote('/v2/advisor/status',fa_site_payload(),fa_pair()['secret'],8);
        if(empty($remote['data']['ok']))fa_fail('Připojení není dostupné.',403);
        fa_ok(array('engine_ok'=>true,'authorization_verified'=>true,'credits_verified'=>false));
    }
    $table=fa_table();
    if($route==='/api/advisor/claim'&&$method==='POST'){
        if($actor['kind']!=='member'||($data['confirmed']??false)!==true)fa_fail('Převod vyžaduje přihlášení a potvrzení.',403);
        $guest=fa_guest(false);if(!$guest)fa_fail('Dočasná historie není dostupná.',404);
        if($wpdb->query('START TRANSACTION')===false)fa_fail('Historie není dostupná.',503);
        $rows=$wpdb->get_results($wpdb->prepare("SELECT id,pending FROM $table WHERE owner=%s AND kind='guest' AND updated_at>=UTC_TIMESTAMP()-INTERVAL 1 DAY FOR UPDATE",$guest['hash']),ARRAY_A);
        if(!$rows){$wpdb->query('ROLLBACK');fa_fail('Dočasná historie není dostupná.',404);}
        foreach($rows as $row)if($row['pending']){$wpdb->query('ROLLBACK');fa_fail('Počkej na dokončení předchozího požadavku.',409);}
        $count=(int)$wpdb->get_var($wpdb->prepare("SELECT COUNT(*) FROM $table WHERE owner=%s",$actor['hash']));
        if($count+count($rows)>100){$wpdb->query('ROLLBACK');fa_fail('Překročen limit historie.',429);}
        $moved=$wpdb->query($wpdb->prepare("UPDATE $table SET owner=%s,kind='member' WHERE owner=%s AND kind='guest' AND pending IS NULL AND updated_at>=UTC_TIMESTAMP()-INTERVAL 1 DAY",$actor['hash'],$guest['hash']));
        if($moved!==count($rows)||$wpdb->query('COMMIT')===false){$wpdb->query('ROLLBACK');fa_fail('Převod nebyl potvrzen.',503);}
        setcookie('fresh_advisor_guest','',array('expires'=>time()-3600,'path'=>'/','secure'=>true,'httponly'=>true,'samesite'=>'Lax'));
        fa_ok(array('moved'=>$moved));
    }
    if($route==='/api/conversations'){
        if($method==='GET'){
            parse_str($parsed['query']??'',$query);
            $archived=($query['archived']??'')==='1'?1:0;$q=fa_safe_text($query['q']??'',100);
            $rows=$wpdb->get_results($wpdb->prepare("SELECT id,title,archived,updated_at FROM $table WHERE owner=%s AND archived=%d AND (kind='member' OR updated_at>=UTC_TIMESTAMP()-INTERVAL 1 DAY) AND title LIKE %s ORDER BY updated_at DESC LIMIT 80",$actor['hash'],$archived,'%'.$wpdb->esc_like($q).'%'),ARRAY_A);
            foreach($rows as &$row)$row['archived']=(bool)$row['archived'];unset($row);
            fa_ok(array('conversations'=>$rows));
        }
        if($method==='POST'){
            // Keep a finite amount of guest storage even if cookies are repeatedly reset.
            if($actor['kind']==='guest'&&(int)$wpdb->get_var("SELECT COUNT(*) FROM $table WHERE kind='guest'")>=1000)fa_fail('Kapacita dočasných rozhovorů je vyčerpána.',429);
            $count=(int)$wpdb->get_var($wpdb->prepare("SELECT COUNT(*) FROM $table WHERE owner=%s",$actor['hash']));
            if($count>=($actor['kind']==='guest'?5:100))fa_fail('Limit rozhovorů. Smaž starší konverzaci.',429);
            $id=wp_generate_uuid4();$now=gmdate('Y-m-d H:i:s');
            if(!$wpdb->insert($table,array('id'=>$id,'owner'=>$actor['hash'],'kind'=>$actor['kind'],'title'=>'Nový chat','messages'=>'[]','created_at'=>$now,'updated_at'=>$now)))fa_fail('Historii nelze vytvořit.',503);
            fa_ok(array('id'=>$id,'persona'=>fa_persona()));
        }
    }
    if(preg_match('#^/api/conversations/([a-f0-9-]{36})$#D',$route,$match)&&fa_uuid($match[1])){
        $id=$match[1];$row=fa_get_thread($id,$actor);
        if(!$row)fa_fail('Rozhovor nenalezen.',404);
        if($method==='GET')fa_ok(array('id'=>$id,'persona'=>fa_persona(),'messages'=>fa_messages($row)));
        if($method==='DELETE'){
            $n=$wpdb->query($wpdb->prepare("DELETE FROM $table WHERE id=%s AND owner=%s AND pending IS NULL",$id,$actor['hash']));
            if($n!==1)fa_fail('Rozhovor právě zpracovává požadavek.',409);fa_ok();
        }
        if($method==='PATCH'){
            $update=array();
            if(isset($data['title']))$update['title']=fa_safe_text($data['title'],190)?:'Nový chat';
            if(isset($data['archived'])&&is_bool($data['archived']))$update['archived']=$data['archived']?1:0;
            if(!$update)fa_fail('Neplatná změna.');
            if($row['pending'])fa_fail('Rozhovor právě zpracovává požadavek.',409);
            if($wpdb->update($table,$update,array('id'=>$id,'owner'=>$actor['hash'],'pending'=>null))===false)fa_fail('Změnu nelze uložit.',503);
            fa_ok();
        }
    }
    if($route==='/api/chat'&&$method==='POST'){
        $id=$data['conversation_id']??'';$rid=$data['request_id']??'';$message=$data['message']??'';
        if(!fa_uuid($id)||!fa_uuid($rid)||!is_string($message)||!trim($message)||mb_strlen($message)>4000)fa_fail('Neplatná zpráva.');
        $message=trim($message);
        if($wpdb->query('START TRANSACTION')===false)fa_fail('Historie není dostupná.',503);
        $row=fa_get_thread($id,$actor,true);
        if(!$row||$row['archived']||$row['pending']){$wpdb->query('ROLLBACK');fa_fail('Rozhovor není dostupný nebo se již zpracovává.',409);}
        $history=fa_messages($row);
        foreach($history as $m)if(($m['id']??'')===$rid){$wpdb->query('ROLLBACK');fa_fail('Požadavek již evidujeme. Neopakuj jej automaticky.',409);}
        if(count($history)>=120){$wpdb->query('ROLLBACK');fa_fail('Rozhovor dosáhl limitu. Začni nový.',429);}
        $history_before=$history;
        $history[]=array('id'=>$rid,'role'=>'user','content'=>$message,'created_at'=>gmdate('c'),'request_state'=>'pending');
        $title=$row['title']==='Nový chat'?mb_substr($message,0,90):$row['title'];
        if($wpdb->update($table,array('messages'=>wp_json_encode($history),'pending'=>$rid,'title'=>$title,'updated_at'=>gmdate('Y-m-d H:i:s')),array('id'=>$id,'owner'=>$actor['hash']))===false){$wpdb->query('ROLLBACK');fa_fail('Požadavek nelze bezpečně uložit.',503);}
        if($wpdb->query('COMMIT')===false)fa_fail('Uložení požadavku nebylo potvrzeno.',503);
        $settings=fa_settings();
        $payload=array_merge(fa_site_payload(),array('request_id'=>$rid,'actor_hash'=>$actor['hash'],'actor_kind'=>$actor['kind'],'engine_key'=>fa_engine_key(),'message'=>$message,'history'=>array_slice($history_before,-10),'knowledge'=>fa_knowledge($message,absint($input['page_id']??0)),'advisor'=>array('name'=>$settings['name'],'tone'=>$settings['tone'],'instruction'=>$settings['instruction'])));
        // No paid call is retried automatically, even if the HTTP response is lost.
        $remote=fa_remote('/v2/advisor/run',$payload,fa_pair()['secret'],115);
        $success=!empty($remote['data']['ok'])&&is_string($remote['data']['reply']??null);
        $history[count($history)-1]['request_state']=$success?'completed':(in_array((int)$remote['status'],array(400,402,403,429),true)?'failed':'unknown');
        if($success)$history[]=array('id'=>wp_generate_uuid4(),'role'=>'assistant','content'=>$remote['data']['reply'],'created_at'=>gmdate('c'));
        $saved=$wpdb->update($table,array('messages'=>wp_json_encode($history),'pending'=>null,'updated_at'=>gmdate('Y-m-d H:i:s')),array('id'=>$id,'owner'=>$actor['hash'],'pending'=>$rid));
        if($saved!==1)fa_fail('Výsledek historie nebyl potvrzen. Neopakuj požadavek.',503);
        if(!$success)fa_fail($remote['data']['error']??'Výsledek není potvrzen.',max(400,min(599,(int)$remote['status'])));
        fa_ok(array('reply'=>$remote['data']['reply'],'persona'=>fa_persona()));
    }
    fa_fail('Nepodporovaná operace.',404);
}
add_action('wp_ajax_fresh_advisor_rpc','fa_rpc');
add_action('wp_ajax_nopriv_fresh_advisor_rpc','fa_rpc');
add_action('wp_enqueue_scripts',function(){
    if(!fa_settings()['enabled']||!fa_connected()||is_admin()||!extension_loaded('mbstring'))return;
    $ajax=fa_url(admin_url('admin-ajax.php'));if(!$ajax)return;
    wp_enqueue_script('fresh-advisor-bridge',plugins_url('bridge.js',__FILE__),array(),FA_VERSION,true);
    $cfg=array('siteId'=>fa_pair()['site_id'],'chatOrigin'=>FA_CHAT,'ajax'=>$ajax.'?action=fresh_advisor_rpc','brand'=>array_merge(fa_brand(),array('width'=>fa_settings()['width'],'position'=>fa_settings()['position'])),'pageId'=>is_singular()?get_queried_object_id():0);
    wp_add_inline_script('fresh-advisor-bridge','window.FreshAdvisorConfig='.wp_json_encode($cfg,JSON_HEX_TAG|JSON_HEX_AMP|JSON_HEX_APOS|JSON_HEX_QUOT).';','before');
});
add_action('delete_user',function($uid){
    global $wpdb;
    $wpdb->delete(fa_table(),array('owner'=>hash_hmac('sha256','member:'.$uid,wp_salt('auth'))));
});
