<?php
/**
 * Plugin Name: News Intelligence
 * Description: Osadza aplikację News Intelligence na stronie WordPress.
 * Version: 1.0.0
 * Author: Project
 */

if (!defined("ABSPATH")) {
    exit;
}

function ni_register_settings() {
    register_setting("ni_settings", "ni_app_url", [
        "type" => "string",
        "sanitize_callback" => "esc_url_raw",
        "default" => "",
    ]);
}
add_action("admin_init", "ni_register_settings");

function ni_add_settings_page() {
    add_options_page(
        "News Intelligence",
        "News Intelligence",
        "manage_options",
        "news-intelligence",
        "ni_render_settings_page"
    );
}
add_action("admin_menu", "ni_add_settings_page");

function ni_render_settings_page() {
    if (!current_user_can("manage_options")) {
        return;
    }
    ?>
    <div class="wrap">
        <h1>News Intelligence</h1>
        <form method="post" action="options.php">
            <?php settings_fields("ni_settings"); ?>
            <table class="form-table" role="presentation">
                <tr>
                    <th scope="row"><label for="ni_app_url">Adres aplikacji</label></th>
                    <td>
                        <input
                            type="url"
                            id="ni_app_url"
                            name="ni_app_url"
                            value="<?php echo esc_attr(get_option("ni_app_url", "")); ?>"
                            class="regular-text"
                            placeholder="https://twoja-domena.pl/news-intelligence/"
                        >
                        <p class="description">Adres utworzony przez konfigurację proxy serwera.</p>
                    </td>
                </tr>
            </table>
            <?php submit_button(); ?>
        </form>
    </div>
    <?php
}

function ni_shortcode($atts) {
    $url = trim((string) get_option("ni_app_url", ""));
    $atts = shortcode_atts(["height" => "900"], $atts, "news_intelligence");
    $height = max(400, min(3000, absint($atts["height"])));

    if ($url === "") {
        return '<p>Najpierw ustaw adres aplikacji w Ustawienia -> News Intelligence.</p>';
    }

    return sprintf(
        '<iframe title="News Intelligence" src="%1$s" width="100%%" height="%2$d" frameborder="0" loading="lazy" allowfullscreen style="border:0;border-radius:12px;background:#0b1020"></iframe>',
        esc_url($url),
        $height
    );
}
add_shortcode("news_intelligence", "ni_shortcode");
