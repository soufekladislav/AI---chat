<?php
/**
 * Plugin Name: Fresh Advisor
 * Description: Webový AI poradce propojený s Fresh Chat a Fresh AI Engine.
 * Version: 0.2.16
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
define('FA_VERSION','0.2.16');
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
function fa_settings(){return wp_parse_args(get_option('fa_settings',array()),array('name'=>'Fresh Advisor','claim'=>'','greeting'=>'S čím ti mohu pomoci?','tone'=>'Přátelský, věcný a užitečný poradce.','instruction'=>'','color'=>'#587900','avatar'=>0,'sources'=>'','source_mode'=>'selected','exclude_sources'=>'','scenarios'=>'','header_html'=>'','welcome_html'=>'','launcher_html'=>'','shortcode_html'=>'','web_search'=>0,'width'=>460,'position'=>'right','theme'=>'light','enabled'=>0));}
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
// Admin-controlled presentation only. Never allow executable markup or form controls.
function fa_html($value,$slot){
    if(!is_string($value))return '';
    $common=array('style'=>true,'class'=>true,'title'=>true);
    $tags=array();
    foreach(array('span','strong','b','em','i','small','br','img') as $tag)$tags[$tag]=$common;
    $tags['img']=array_merge($common,array('src'=>true,'alt'=>true,'width'=>true,'height'=>true));
    if(!in_array($slot,array('launcher','shortcode'),true)){
        foreach(array('div','p','h2','h3','h4','ul','ol','li') as $tag)$tags[$tag]=$common;
        $tags['a']=array_merge($common,array('href'=>true,'target'=>true,'rel'=>true));
    }
    $html=wp_kses(mb_substr($value,0,6000,'UTF-8'),$tags,array('https','http'));
    // Images must be public absolute URLs from this site's own origin. Links may be external.
    $html=preg_replace_callback('/<img\b[^>]*>/i',function($m){
        if(!preg_match('/\bsrc\s*=\s*(["\'])(.*?)\1/i',$m[0],$src)||!fa_url(html_entity_decode($src[2],ENT_QUOTES,'UTF-8')))return '';
        return $m[0];
    },$html);
    return $html;
}
function fa_ids($raw){return array_slice(array_values(array_unique(array_filter(array_map('absint',preg_split('/[\s,;]+/',is_string($raw)?$raw:''))))),0,250);}
function fa_public_source($post){
    if(!$post instanceof WP_Post||!in_array($post->post_type,array('post','page','product'),true)||$post->post_status!=='publish'||$post->post_password||!is_post_publicly_viewable($post))return false;
    $id=(int)$post->ID;
    if(in_array($id,fa_ids(fa_settings()['exclude_sources']),true))return false;
    if(class_exists('ARC_Premium')&&is_callable(array('ARC_Premium','is_child'))&&ARC_Premium::is_child($id))return false;
    foreach(array('woocommerce_myaccount_page_id','woocommerce_cart_page_id','woocommerce_checkout_page_id') as $opt)if($id===(int)get_option($opt,0))return false;
    // Do not expose source of member-only app pages or dynamic shortcodes.
    if(preg_match('/\[(?:arc_|ar_|fresh_community|woocommerce_my_account|woocommerce_checkout|woocommerce_cart)/i',$post->post_content))return false;
    if($post->post_type==='product'){
        if(!function_exists('wc_get_product'))return false;
        $product=wc_get_product($id);if(!$product||!$product->is_visible())return false;
    }
    // Other membership/security plugins can deny access. Never elevate a denial.
    return apply_filters('fresh_advisor_public_source',true,$post)===true;
}
function fa_source_row($post){
    if(!fa_public_source($post))return null;
    $url=fa_url(get_permalink($post));if(!$url)return null;
    $content=wp_strip_all_tags(strip_shortcodes($post->post_excerpt?:$post->post_content));
    $row=array('source_id'=>(string)$post->ID,'title'=>fa_safe_text($post->post_title,180),'url'=>$url,'type'=>$post->post_type,'excerpt'=>fa_safe_text(html_entity_decode($content,ENT_QUOTES,'UTF-8'),1000));
    $image=fa_url(get_the_post_thumbnail_url($post,'medium'));
    if($image&&strpos($image,fa_origin().'/')===0)$row['image']=$image;
    if($post->post_type==='product'){
        $product=wc_get_product($post->ID);
        $row['price']=fa_safe_text(html_entity_decode(wp_strip_all_tags($product->get_price_html())),120);
        $row['in_stock']=$product->is_in_stock();
        $attributes=array();
        foreach($product->get_attributes() as $key=>$attribute){
            if(!is_object($attribute)||!is_callable(array($attribute,'get_visible'))||!$attribute->get_visible())continue;
            $value=$product->get_attribute($key);
            if($value)$attributes[]=fa_safe_text(wc_attribute_label($key).': '.$value,180);
            if(count($attributes)>=8)break;
        }
        if($attributes)$row['attributes']=fa_safe_text(implode('; ',$attributes),400);
    }
    return $row;
}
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
            $new['theme']=($_POST['theme']??'')==='dark'?'dark':'light';
            $new['sources']=implode(',',fa_ids(wp_unslash($_POST['sources']??'')));
            $new['exclude_sources']=implode(',',fa_ids(wp_unslash($_POST['exclude_sources']??'')));
            $new['source_mode']=($_POST['source_mode']??'')==='public'&&!empty($_POST['public_confirm'])?'public':'selected';
            $new['scenarios']=fa_safe_text(wp_unslash($_POST['scenarios']??''),3000);
            foreach(array('header','welcome','launcher','shortcode') as $slot)$new[$slot.'_html']=fa_html(wp_unslash($_POST[$slot.'_html']??''),$slot);
            $new['web_search']=!empty($_POST['web_search'])?1:0;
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
    <tr><th><label for="fa-theme">Režim vzhledu chatu</label></th><td><select id="fa-theme" name="theme"><option value="light" <?php selected($s['theme'],'light');?>>Světlý</option><option value="dark" <?php selected($s['theme'],'dark');?>>Tmavý</option></select><p class="description">Platí pro celý panel a historii poradce. Vlastní HTML může obsahovat explicitní barvy. Na mobilu se tlačítko automaticky posune nad viditelné spodní menu Fresh Community.</p></td></tr>
    <tr><th>Avatar</th><td><input type="number" id="fa-avatar" name="avatar" min="0" value="<?php echo esc_attr($s['avatar']);?>"><button type="button" class="button" id="fa-media">Vybrat z médií</button><p class="description">ID obrázku z knihovny médií; 0 = výchozí logo.</p></td></tr>
    <tr><th>Obchodní scénáře</th><td><textarea name="scenarios" rows="8" class="large-text" placeholder="Pokud návštěvník hledá dárek, zjisti rozpočet a zájem. Nabídni nejvýše tři relevantní veřejné produkty. Pokud se ptá na aktivitu, nejdříve poraď, potom doporuč komunitu."><?php echo esc_textarea($s['scenarios']);?></textarea><p class="description">Pravidla podle situace zákazníka, ne povinný prodej v každé odpovědi. Max. 3000 znaků. Volitelně na konci řádku přidej | hledat: výraz, výraz, výraz. Výrazy se použijí při shodě slov v názvu scénáře (před první dvojtečkou) a dotazu, pouze v povoleném veřejném vyhledávání.</p></td></tr>
    <?php foreach(array('header'=>'HTML hlavička','welcome'=>'HTML pozdrav nového chatu','launcher'=>'HTML spouštěcí tlačítko','shortcode'=>'HTML tlačítko v obsahu (shortcode)') as $slot=>$label):?>
    <tr><th><?php echo esc_html($label);?></th><td><textarea name="<?php echo esc_attr($slot);?>_html" class="large-text code" rows="5"><?php echo esc_textarea($s[$slot.'_html']);?></textarea><p class="description">Volitelné. Bezpečné HTML, formátování, inline styly a obrázky z tohoto webu. Prázdné = původní vzhled. Bez skriptů, formulářů a obsluh událostí. <?php echo $slot==='shortcode'?'Vlož [fresh_advisor_button] do widgetu Shortcode nebo obsahu stránky. Obsah smí být span, strong, small, img a další jednoduché inline prvky; nepřidávej vlastní button ani odkaz.':($slot==='launcher'?'Obsah tlačítka se stále otevírá jedním kliknutím.':'Ovládací prvky chatu zůstávají standardní.');?></p></td></tr>
    <?php endforeach;?>
    <tr><th>Znalostní zdroje</th><td><select name="source_mode"><option value="selected" <?php selected($s['source_mode'],'selected');?>>Pouze vybrané veřejné zdroje</option><option value="public" <?php selected($s['source_mode'],'public');?>>Automaticky vyhledávat veřejné články, stránky a produkty</option></select><p><label><input type="checkbox" name="public_confirm" value="1" <?php checked($s['source_mode'],'public');?>> Potvrzuji, že automatický režim smí používat publikovaný veřejný obsah. Případné další členské ochrany musím vyloučit.</label></p>
    <p>Název, adresa a popis webu se předávají vždy. Zdroje vybereš podle názvu:</p>
    <select id="fa-source-picker"><option value="">Vyber stránku, článek či produkt…</option><?php foreach(get_posts(array('post_type'=>array('page','post','product'),'post_status'=>'publish','has_password'=>false,'numberposts'=>250,'orderby'=>'modified','suppress_filters'=>false)) as $post):if(!fa_public_source($post))continue;?><option value="<?php echo esc_attr($post->ID);?>"><?php echo esc_html($post->post_title.' ['.$post->post_type.' #'.$post->ID.']');?></option><?php endforeach;?></select> <button type="button" class="button" id="fa-add-source">Přidat zdroj</button>
    <textarea id="fa-sources" name="sources" rows="3" class="large-text" placeholder="123, 456, 789"><?php echo esc_textarea($s['sources']);?></textarea>
    <label>Vyloučené zdroje (ID)<input name="exclude_sources" class="large-text" value="<?php echo esc_attr($s['exclude_sources']);?>"></label><p class="description">Fresh Community Premium podstránky, neveřejné a heslem chráněné položky i účtové stránky WooCommerce jsou automaticky vyloučené. Další pluginy mohou odmítnout přístup filtrem fresh_advisor_public_source. Automatický režim nezaručuje rozpoznání každého externího paywallu.</p></td></tr>
    <tr><th>Internet</th><td><label><input type="checkbox" name="web_search" value="1" <?php checked($s['web_search'],1);?>> Povolit automatické vyhledávání na internetu</label><p class="description">Vyhledávání zajišťuje Fresh AI Engine prostřednictvím stávajícího konektoru a jeho kreditů; přednost mají relevantní vlastní zdroje. Vypnutí zablokuje externí vyhledávání i při ručním dotazu. Vyhledávací dotaz se předává externí službě. Obecné znalosti modelu fungují i bez něj.</p></td></tr>
    <tr><th>Aktivace</th><td><label><input name="enabled" type="checkbox" value="1" <?php checked($s['enabled'],1);?>> Zobrazovat plovoucího poradce na webu</label><p class="description">Provozní limity nastav v superadministraci Chatu. Pilot je textový. Hosté: dočasná historie; přihlášení: historie v účtu tohoto webu.</p></td></tr></table>
    <?php submit_button('Uložit nastavení');?></form></div>
    <script>document.getElementById('fa-add-source').addEventListener('click',function(){const id=document.getElementById('fa-source-picker').value;const field=document.getElementById('fa-sources');if(id)field.value=Array.from(new Set(field.value.split(/[\s,;]+/).filter(Boolean).concat(id))).join(', ');});document.getElementById('fa-media').addEventListener('click',function(){const picker=wp.media({title:'Avatar poradce',library:{type:'image'},multiple:false});picker.on('select',function(){document.getElementById('fa-avatar').value=picker.state().get('selection').first().get('id');});picker.open();});</script>
    <?php
}
function fa_uuid($id){return is_string($id)&&preg_match('/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/D',$id);}
function fa_url($url){
    if(!is_string($url)||strpos($url,fa_origin().'/')!==0)return '';
    return esc_url_raw($url,array('https'));
}
function fa_brand(){
    $s=fa_settings();$avatar=$s['avatar']?wp_get_attachment_image_url($s['avatar'],'thumbnail'):'';
    return array('name'=>$s['name'],'claim'=>$s['claim'],'color'=>$s['color'],'theme'=>$s['theme']==='dark'?'dark':'light','avatar'=>fa_url($avatar),'origin'=>fa_origin(),'headerHtml'=>fa_html($s['header_html'],'header'),'welcomeHtml'=>fa_html($s['welcome_html'],'welcome'),'launcherHtml'=>fa_html($s['launcher_html'],'launcher'));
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
function fa_registration_url(){
    if(function_exists('wc_get_page_permalink')&&get_option('woocommerce_enable_myaccount_registration')==='yes')return fa_login_url();
    return get_option('users_can_register')?fa_url(wp_registration_url()):'';
}
function fa_search_terms($text,$limit=600){
    $text=mb_strtolower(remove_accents(fa_safe_text($text,$limit)));
    $terms=preg_split('/[^\p{L}\p{N}]+/u',$text,-1,PREG_SPLIT_NO_EMPTY);
    $stop=array('ahoj','cau','dobry','den','mel','mit','sebou','sebe','klukama','chtel','chtela','jak','jsou','jsem','pro','kde','ktere','ktery','muzes','prosim','nejake','informace','vyhledej','najdi','chci','webu','tomto','mate','mama','about','what','the','and','neco','potrebuji','potrebuju','potreboval','bych','mohu','mam','ano','diky','nekoho','nekomu','predat','sverit','praci','prace','delam','delat','proste','bude','jen','pouze','vim','kdo','hledam','shanim','konkretne','rada','poradit','misto','toto','tohle','nepotrebuji','nechci');
    return array_values(array_unique(array_filter($terms,function($term)use($stop){return mb_strlen($term)>=3&&!in_array($term,$stop,true); })));
}
function fa_search_stem($word){
    $word=mb_strtolower(remove_accents($word));
    $n=mb_strlen($word);
    // Bounded prefix recall for inflected words, independent of catalogue sector.
    return $n>=7?mb_substr($word,0,5):($n>=4?mb_substr($word,0,3):$word);
}
function fa_search_stems($words){
    return array_values(array_unique(array_map('fa_search_stem',$words)));
}
function fa_catalog_intent($message){
    $text=mb_strtolower(remove_accents($message));
    return (bool)preg_match('/\b(?:koup\w*|objedn\w*|shanim|hledam|produkt\w*|nabidk\w*|cen\w*|darek|darky|(?:potrebuji|potrebuju|chci|chtel bych|hledam|shanim)\s+(?:\w+\s+){0,4}(?:nekoho|nekomu|specialist\w*|firmu|dodavatel\w*|cloveka|pracovnik\w*|externi kapacitu))\b/u',$text);
}
function fa_context_search($message,$history,$name,$scenarios){
    $words=array_values(array_diff(fa_search_terms($message),fa_search_terms($name)));
    $current=fa_search_stems($words);
    $normalized=mb_strtolower(remove_accents($message));
    $refine=(bool)preg_match('/\b(?:vim co delam|konkretne|rozpocet|radeji|spise|posli odkaz|tohle uz mam|i okoli|pouze realizaci)\b/u',$normalized);
    $catalog=fa_catalog_intent($message);
    $context=array();
    // Only prior user turns, never assistant-generated product claims. A new
    // unrelated substantive topic stops inheritance; current subject stays first.
    foreach(array_reverse(array_slice($history,-10)) as $previous){
        if(($previous['role']??'')!=='user'||!is_string($previous['content']??null))continue;
        $prior=$previous['content'];
        $priorwords=array_values(array_diff(fa_search_terms($prior),fa_search_terms($name)));
        if(!$priorwords)continue;
        if(!array_intersect($current,fa_search_stems($priorwords))&&!$refine)break;
        $context=$priorwords;
        $catalog=$catalog||fa_catalog_intent($prior);
        break;
    }
    $aliases=fa_scenario_search_terms($scenarios,$message);
    if($context&&!$aliases){
        // Alias triggers can survive a genuine continuation.
        $aliases=fa_scenario_search_terms($scenarios,implode(' ',$context));
    }
    // Scenario hints remain optional; current user and inherited subject are ranked
    // before noise from generic verbs. Do not query all catalogue products blindly.
    $all=array_slice(array_values(array_unique(array_merge($words,$context))),0,12);
    $query=array_slice(array_values(array_unique(array_merge($aliases,fa_search_stems($all)))),0,5);
    return array('words'=>$all,'query'=>$query,'aliases'=>$aliases,'catalog'=>$catalog);
}
function fa_match_score($value,$words,$weight){
    $tokens=fa_search_terms($value,3000);
    $stems=fa_search_stems($tokens);
    $score=0;
    foreach(array_unique($words) as $word){
        if(in_array($word,$tokens,true))$score+=2*$weight;
        elseif(in_array(fa_search_stem($word),$stems,true))$score+=$weight;
    }
    return $score;
}
// Optional per-site scenario aliases: "vandr, kempování: advice | hledat: batoh, spacák".
function fa_scenario_search_terms($scenarios,$message){
    $query=fa_search_terms(remove_accents($message));
    $result=array();
    foreach(preg_split('/\R/u',$scenarios) as $line){
        $parts=preg_split('/\s*\|\s*hledat\s*:/iu',$line,2);
        if(count($parts)!==2)continue;
        $heading=explode(':',$parts[0],2)[0];
        $triggers=fa_search_terms(remove_accents($heading));
        if(!array_intersect($query,$triggers))continue;
        foreach(explode(',',$parts[1]) as $term){
            $term=trim(fa_safe_text($term,60));
            if(mb_strlen($term)>=3)$result[]=$term;
        }
    }
    return array_slice(array_values(array_unique($result)),0,3);
}
function fa_balanced_sources($items,$limit=8,$product_first=false){
    $products=array();$editorial=array();
    foreach($items as $item){
        if($item['data']['type']==='product')$products[]=$item['data'];else $editorial[]=$item['data'];
    }
    $result=$product_first?array_splice($products,0,min(5,$limit)):array();
    // Give real service/product requests enough catalogue choices; mixed questions alternate.
    while(count($result)<$limit&&($products||$editorial)){
        if($product_first&&$editorial){$result[]=array_shift($editorial);continue;}
        if($products&&count($result)<$limit)$result[]=array_shift($products);
        if($editorial&&count($result)<$limit)$result[]=array_shift($editorial);
    }
    return $result;
}
function fa_product_taxonomies(){
    return array_values(array_filter(get_object_taxonomies('product','names'),function($t){
        return $t==='product_cat'||$t==='product_tag'||strpos($t,'pa_')===0;
    }));
}
function fa_knowledge($message,$page_id,$history=array(),$actor_kind='guest'){
    $s=fa_settings();$ids=fa_ids($s['sources']);$auto=$s['source_mode']==='public';
    $site=array('name'=>fa_safe_text(get_bloginfo('name'),180),'description'=>fa_safe_text(get_bloginfo('description'),400),'url'=>fa_origin().'/','language'=>fa_safe_text(get_bloginfo('language'),20));
    $args=array('post_type'=>array('post','page','product'),'post_status'=>'publish','has_password'=>false,'suppress_filters'=>false);
    $posts=array();$page=null;
    $retrieval=fa_context_search($message,$history,$s['name'],$s['scenarios']);
    $words=array_values(array_unique(array_merge($retrieval['aliases'],$retrieval['words'])));
    $query_terms=$retrieval['query'];
    if($ids)$posts=get_posts(array_merge($args,array('post__in'=>$ids,'numberposts'=>250)));
    if($auto){
        // Search the entire public WP catalogue, not a recently exported slice.
        // Bound results per query; search products separately so blog hits cannot crowd them out.
        $types=array('post','page','product');
        foreach($query_terms as $term){
            foreach($types as $type){
                $posts=array_merge($posts,get_posts(array_merge($args,array('post_type'=>$type,'s'=>$term,'numberposts'=>12,'orderby'=>'relevance'))));
            }
            if(post_type_exists('product')){
                $taxonomies=fa_product_taxonomies();
                if($taxonomies){
                    $matches=get_terms(array('taxonomy'=>$taxonomies,'name__like'=>$term,'hide_empty'=>true,'number'=>8));
                    if(!is_wp_error($matches)&&$matches){
                        $clauses=array('relation'=>'OR');
                        foreach($taxonomies as $taxonomy){
                            $matching_ids=array_map(function($t){return (int)$t->term_id;},array_filter($matches,function($t)use($taxonomy){return $t->taxonomy===$taxonomy;}));
                            if($matching_ids)$clauses[]=array('taxonomy'=>$taxonomy,'field'=>'term_id','terms'=>$matching_ids);
                        }
                        if(count($clauses)>1)$posts=array_merge($posts,get_posts(array_merge($args,array('post_type'=>'product','numberposts'=>15,'tax_query'=>$clauses))));
                    }
                }
                $posts=array_merge($posts,get_posts(array_merge($args,array('post_type'=>'product','numberposts'=>8,'meta_query'=>array(array('key'=>'_sku','value'=>$term,'compare'=>'LIKE'))))));
            }
        }
        // Broad introductions use the site guide and current page; no random products.
    }
    if($page_id&&($auto||in_array($page_id,$ids,true)))$page=fa_source_row(get_post($page_id));
    // Public page identity only when approved by selected/auto policy, no browser-supplied title/body.
    $items=array();$seen=array();$guide=array();
    foreach($posts as $post){
        if(isset($seen[$post->ID]))continue;$seen[$post->ID]=true;
        $row=fa_source_row($post);if(!$row)continue;
        $score=fa_match_score($row['title'],$words,4)+fa_match_score($row['excerpt'],$words,2);
        // Score the public full description too; short product excerpts often
        // omit the exact customer's wording. The response remains byte bounded.
        $body=wp_strip_all_tags(strip_shortcodes($post->post_content));
        $score+=fa_match_score(mb_substr($body,0,3000),$words,1);
        if($post->post_type==='product'){
            $product=wc_get_product($post->ID);
            $sku=mb_strtolower(remove_accents((string)$product->get_sku()));
            $terms=wp_get_post_terms($post->ID,fa_product_taxonomies(),array('fields'=>'names'));
            $tax=is_wp_error($terms)?'':implode(' ',$terms);
            $score+=fa_match_score($tax,$words,3)+fa_match_score($row['attributes']??'',$words,5);
            foreach($words as $word)if($sku&&mb_strpos($sku,$word)!==false)$score+=8;
        }
        if((int)$post->ID===$page_id)$score+=4;
        if(in_array((int)$post->ID,$ids,true)&&$post->post_type==='page'&&count($guide)<12)
            $guide[]=array('source_id'=>$row['source_id'],'title'=>$row['title'],'url'=>$row['url'],'image'=>$row['image']??'','excerpt'=>fa_safe_text($row['excerpt'],220),'type'=>'page');
        if($score>0||(!$auto&&in_array((int)$post->ID,$ids,true)))$items[]=array('score'=>$score,'data'=>$row);
    }
    usort($items,function($a,$b){return $b['score']<=>$a['score'];});
    $sources=fa_balanced_sources($items,8,$retrieval['catalog']);
    foreach($sources as &$source)$source['excerpt']=fa_safe_text($source['excerpt'],480);unset($source);
    $out=array('site'=>$site,'page'=>$page,'sources'=>$sources,'guide'=>$guide,'visitor'=>array('kind'=>$actor_kind,'login_url'=>$actor_kind==='guest'?fa_login_url():'','registration_enabled'=>$actor_kind==='guest'&&!!fa_registration_url(),'registration_url'=>$actor_kind==='guest'?fa_registration_url():''),'source_mode'=>$auto?'public':'selected','note'=>$sources?'Vybrané veřejné zdroje, načtené při dotazu.':'Obsahové zdroje nejsou nastavené; základní identita webu je dostupná.');
    // Keep payload below the central byte cap even for non-ASCII text.
    while(strlen(wp_json_encode($out,JSON_UNESCAPED_UNICODE))>12500&&count($out['guide']))array_pop($out['guide']);
    while(strlen(wp_json_encode($out,JSON_UNESCAPED_UNICODE))>12500&&count($out['sources']))array_pop($out['sources']);
    return $out;
}
function fa_fail($message,$status=400){wp_send_json(array('ok'=>false,'error'=>$message),$status);}
function fa_ok($data=array()){wp_send_json(array_merge(array('ok'=>true),$data));}
// A failed health check is not proof that the visitor's WordPress identity
// changed. Fail closed for actual authorization denial, but leave an existing
// authorized conversation intact during an upstream outage. No paid retry.
function fa_require_advisor_status($remote){
    $status=(int)($remote['status']??0);
    if($status>=200&&$status<300&&!empty($remote['data']['ok']))return;
    if(in_array($status,array(401,403),true))fa_fail('Web není připojen nebo nemá oprávnění.',403);
    fa_fail('Fresh Chat je dočasně nedostupný. Zkus to znovu.',503);
}
function fa_get_thread($id,$actor,$lock=false){
    global $wpdb;
    return $wpdb->get_row($wpdb->prepare("SELECT * FROM ".fa_table()." WHERE id=%s AND owner=%s AND (kind='member' OR updated_at>=UTC_TIMESTAMP()-INTERVAL 1 DAY)".($lock?" FOR UPDATE":""),$id,$actor['hash']),ARRAY_A);
}
function fa_history_context($history){
    $recent=array();$older=array();$history=array_slice($history,-120);$n=count($history);
    foreach($history as $i=>$m){
        if(!in_array($m['role']??'',array('user','assistant'),true)||!is_string($m['content']??null))continue;
        $row=array('role'=>$m['role'],'content'=>mb_substr($m['content'],0,$i>=max(0,$n-10)?2000:500));
        if(fa_uuid($m['id']??''))$row['id']=$m['id'];
        if($i>=max(0,$n-10))$recent[]=$row;else $older[]=$row;
    }
    // Preserve earliest available user goal and newest older turns within the transport budget.
    while(strlen(wp_json_encode(array_merge($older,$recent)))>45000&&count($older)>1)array_splice($older,1,1);
    while(strlen(wp_json_encode(array_merge($older,$recent)))>45000&&$older)array_shift($older);
    while(strlen(wp_json_encode($recent))>45000&&count($recent)>1)array_shift($recent);
    return array_merge($older,$recent);
}
function fa_messages($row){$data=json_decode($row['messages'],true);return is_array($data)?$data:array();}
function fa_bootstrap($actor){
    global $wpdb;$table=fa_table();
    $rows=$wpdb->get_results($wpdb->prepare("SELECT id,title,archived,updated_at FROM $table WHERE owner=%s AND archived=0 AND (kind='member' OR updated_at>=UTC_TIMESTAMP()-INTERVAL 1 DAY) ORDER BY updated_at DESC LIMIT 80",$actor['hash']),ARRAY_A);
    if(!is_array($rows))fa_fail('Historie není dostupná.',503);
    foreach($rows as &$row)$row['archived']=(bool)$row['archived'];unset($row);
    $last=null;
    if($rows){$row=fa_get_thread($rows[0]['id'],$actor);if($row)$last=array('id'=>$row['id'],'persona'=>fa_persona(),'messages'=>fa_messages($row));}
    return array('conversations'=>$rows,'latest'=>$last);
}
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
        $remote=fa_remote('/v2/advisor/status',array_merge(fa_site_payload(),array('check_search'=>!empty(fa_settings()['web_search']))),fa_pair()['secret'],15);
        fa_require_advisor_status($remote);
        fa_ok(array('config'=>array('persona'=>fa_persona(),'brand'=>fa_brand(),'initial'=>fa_bootstrap($actor),'webSearch'=>!empty(fa_settings()['web_search'])&&!empty($remote['data']['web_search']),'guest'=>$actor['kind']==='guest','canClaimGuest'=>$actor['kind']==='member'&&fa_guest_count()>0,'loginUrl'=>fa_login_url(),'displayName'=>'','draftNamespace'=>hash('sha256',fa_pair()['site_id'].':'.$actor['hash']),'context'=>array('module_label'=>'Poradce webu'),'articleVoiceOneClick'=>true),'actor'=>$actor['hash']));
    }
    if($op!=='api'||!is_string($input['actor']??null)||!hash_equals($actor['hash'],$input['actor']))fa_fail('Identita se změnila. Otevři chat znovu.',403);
    $path=$input['path']??'';$method=$input['method']??'';$data=is_array($input['body']??null)?$input['body']:array();
    if(!is_string($path)||strlen($path)>400)fa_fail('Neplatné API.');
    $parsed=wp_parse_url($path);$route=$parsed['path']??'';
    if($route==='/api/advisor/article'&&$method==='POST'){
        // Resolve only the approved public post; never proxy arbitrary URLs or private pages.
        $url=fa_url($data['href']??null);
        if(!$url||strlen($url)>2000)fa_fail('Článek není dostupný.',404);
        $post=get_post(url_to_postid($url));$settings=fa_settings();
        if(!fa_public_source($post)||$post->post_type!=='post'||($settings['source_mode']!=='public'&&!in_array((int)$post->ID,fa_ids($settings['sources']),true)))fa_fail('Článek není dostupný pro předčítání.',404);
        $canonical=fa_url(get_permalink($post));if(!$canonical)fa_fail('Článek není dostupný.',404);
        fa_ok(array('article'=>array('url'=>$canonical,'title'=>fa_safe_text($post->post_title,180))));
    }
    if($route==='/api/status'||$route==='/api/context'){
        if($method!=='GET')fa_fail('Neplatná metoda.',405);
        $remote=fa_remote('/v2/advisor/status',array_merge(fa_site_payload(),array('check_search'=>false)),fa_pair()['secret'],8);
        fa_require_advisor_status($remote);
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
        $diagnostic_test=false;
        if($actor['kind']==='member'&&current_user_can('manage_options')&&strpos($message,'/diag ')===0&&trim(substr($message,6))!==''){
            $message=trim(substr($message,6));$diagnostic_test=true;
        }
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
        $payload=array_merge(fa_site_payload(),array('request_id'=>$rid,'actor_hash'=>$actor['hash'],'actor_kind'=>$actor['kind'],'engine_key'=>fa_engine_key(),'message'=>$message,'diagnostic_test'=>$diagnostic_test,'diagnostic_thread_id'=>$diagnostic_test?$id:null,'history'=>fa_history_context($history_before),'knowledge'=>fa_knowledge($message,absint($input['page_id']??0),$history_before,$actor['kind']),'advisor'=>array('name'=>$settings['name'],'tone'=>$settings['tone'],'instruction'=>$settings['instruction'],'scenarios'=>$settings['scenarios'],'web_search'=>!empty($settings['web_search']))));
        // No paid call is retried automatically, even if the HTTP response is lost.
        $remote=fa_remote('/v2/advisor/run',$payload,fa_pair()['secret'],115);
        $success=!empty($remote['data']['ok'])&&is_string($remote['data']['reply']??null);
        $history[count($history)-1]['request_state']=$success?'completed':(in_array((int)$remote['status'],array(400,402,403,429),true)?'failed':'unknown');
        $cards=$success&&is_array($remote['data']['cards']??null)?array_slice($remote['data']['cards'],0,4):array();
        $meta=array('cards'=>$cards,'request_id'=>$rid);
        if($success&&fa_uuid($remote['data']['run_id']??''))$meta['job_id']=$remote['data']['run_id'];
        if($success)$history[]=array('id'=>wp_generate_uuid4(),'role'=>'assistant','content'=>$remote['data']['reply'],'created_at'=>gmdate('c'),'meta'=>$meta);
        $saved=$wpdb->update($table,array('messages'=>wp_json_encode($history),'pending'=>null,'updated_at'=>gmdate('Y-m-d H:i:s')),array('id'=>$id,'owner'=>$actor['hash'],'pending'=>$rid));
        if($saved!==1)fa_fail('Výsledek historie nebyl potvrzen. Neopakuj požadavek.',503);
        if(!$success)fa_fail($remote['data']['error']??'Výsledek není potvrzen.',max(400,min(599,(int)$remote['status'])));
        fa_ok(array('reply'=>$remote['data']['reply'],'persona'=>fa_persona(),'meta'=>$meta,'messages'=>$history));
    }
    fa_fail('Nepodporovaná operace.',404);
}
add_action('wp_ajax_fresh_advisor_rpc','fa_rpc');
add_action('wp_ajax_nopriv_fresh_advisor_rpc','fa_rpc');
// A native button, not a second chat instance. Multiple shortcodes share the bridge.
function fa_shortcode_button($atts=array()){
    if(!extension_loaded('mbstring')||!fa_settings()['enabled']||!fa_connected()||!fa_url(admin_url('admin-ajax.php')))return '';
    $s=fa_settings();
    $atts=shortcode_atts(array('label'=>'Zeptat se poradce'),$atts,'fresh_advisor_button');
    $label=fa_safe_text($atts['label'],120)?:'Zeptat se poradce';
    $html=fa_html($s['shortcode_html'],'shortcode');
    $color=sanitize_hex_color($s['color'])?:'#587900';
    $rgb=sscanf($color,'#%02x%02x%02x');
    if(strlen($color)===4)$color='#'.$color[1].$color[1].$color[2].$color[2].$color[3].$color[3];
    $rgb=sscanf($color,'#%02x%02x%02x');
    $lum=0;
    foreach($rgb as $i=>$v){$v=$v/255;$lum+=array(.2126,.7152,.0722)[$i]*($v<=.04045?$v/12.92:pow(($v+.055)/1.055,2.4));}
    $ink=$lum>.179?'#17251a':'#ffffff';
    $style=$html?'display:inline-flex;align-items:center;justify-content:center;max-width:100%;padding:0;border:0;background:transparent;box-shadow:none;cursor:pointer;font:inherit;color:inherit;':'display:inline-flex;align-items:center;justify-content:center;max-width:100%;padding:12px 20px;border:0;border-radius:999px;background:'.$color.';color:'.$ink.';font:inherit;font-weight:600;cursor:pointer;';
    return '<button type="button" class="fresh-advisor-inline-button" data-fresh-advisor-open aria-label="'.esc_attr($label).'" aria-controls="fresh-advisor-panel" aria-expanded="false" style="'.esc_attr($style).'">'.($html?:esc_html($label)).'</button>';
}
add_shortcode('fresh_advisor_button','fa_shortcode_button');
add_action('wp_enqueue_scripts',function(){
    if(!fa_settings()['enabled']||!fa_connected()||is_admin()||!extension_loaded('mbstring'))return;
    $ajax=fa_url(admin_url('admin-ajax.php'));if(!$ajax)return;
    wp_enqueue_script('fresh-advisor-bridge',plugins_url('bridge.js',__FILE__),array(),FA_VERSION,true);
    $cfg=array('siteId'=>fa_pair()['site_id'],'chatOrigin'=>FA_CHAT,'ajax'=>$ajax.'?action=fresh_advisor_rpc','brand'=>array_merge(fa_brand(),array('width'=>fa_settings()['width'],'position'=>fa_settings()['position'])),'pageId'=>is_singular()?get_queried_object_id():(is_home()?absint(get_option('page_for_posts',0)):0));
    // Only identify an approved public article on its own page. No full article is sent by PHP.
    if(is_singular('post')){
        $post=get_post($cfg['pageId']);$settings=fa_settings();
        if(fa_public_source($post)&&($settings['source_mode']==='public'||in_array((int)$post->ID,fa_ids($settings['sources']),true))){
            $url=fa_url(get_permalink($post));
            if($url)$cfg['article']=array('url'=>$url,'title'=>fa_safe_text($post->post_title,180));
        }
    }
    wp_add_inline_script('fresh-advisor-bridge','window.FreshAdvisorConfig='.wp_json_encode($cfg,JSON_HEX_TAG|JSON_HEX_AMP|JSON_HEX_APOS|JSON_HEX_QUOT).';','before');
});
add_action('delete_user',function($uid){
    global $wpdb;
    $wpdb->delete(fa_table(),array('owner'=>hash_hmac('sha256','member:'.$uid,wp_salt('auth'))));
});
