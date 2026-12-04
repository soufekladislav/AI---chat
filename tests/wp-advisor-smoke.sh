#!/usr/bin/env bash
set -euo pipefail
php -r 'exit(extension_loaded("mysqli")&&extension_loaded("mbstring")?0:1);' || {
  sudo apt-get update -qq
  sudo apt-get install -y -qq php-mysql php-mbstring
}
php -r '$c=new mysqli("127.0.0.1","root","fresh-test-root","",3306);$c->query("CREATE DATABASE fresh_advisor_wp_test");$c->query("GRANT ALL ON fresh_advisor_wp_test.* TO fresh_test@\"%\"");'
mkdir -p /tmp/fa-wp
curl --fail --silent --show-error --location --retry 2 --max-time 60 https://wordpress.org/wordpress-6.8.3.tar.gz | tar -xz -C /tmp/fa-wp --strip-components=1
cat > /tmp/fa-wp/wp-config.php <<'PHP'
<?php
define('DB_NAME','fresh_advisor_wp_test');
define('DB_USER','fresh_test');
define('DB_PASSWORD','fresh-test-password');
define('DB_HOST','127.0.0.1:3306');
define('DB_CHARSET','utf8mb4');
define('DB_COLLATE','');
define('WP_HOME','https://advisor.example.test');
define('WP_SITEURL','https://advisor.example.test');
define('DISABLE_WP_CRON',true);
define('WP_DEBUG',false);
define('AUTH_KEY','ci-test-only-auth-key');
define('SECURE_AUTH_KEY','ci-test-only-secure-key');
define('LOGGED_IN_KEY','ci-test-only-login-key');
define('NONCE_KEY','ci-test-only-nonce-key');
define('AUTH_SALT','ci-test-only-auth-salt');
define('SECURE_AUTH_SALT','ci-test-only-secure-salt');
define('LOGGED_IN_SALT','ci-test-only-login-salt');
define('NONCE_SALT','ci-test-only-nonce-salt');
$_SERVER['HTTPS']='on';
$_SERVER['HTTP_HOST']='advisor.example.test';
$table_prefix='wp_';
if(!defined('ABSPATH'))define('ABSPATH',__DIR__.'/');
require_once ABSPATH.'wp-settings.php';
PHP
mkdir -p /tmp/fa-wp/wp-content/mu-plugins
cp tests/wp-advisor-http-mock.php /tmp/fa-wp/wp-content/mu-plugins/
unzip -q download/fresh-advisor/fresh-advisor.zip -d /tmp/fa-wp/wp-content/plugins
php tests/wp-advisor-fixture.php /tmp/fa-wp /tmp/fa-wp-fixture.json
python tests/wp-advisor-smoke.py /tmp/fa-wp /tmp/fa-wp-fixture.json || { cat /tmp/fa-wp-server.log; exit 1; }
