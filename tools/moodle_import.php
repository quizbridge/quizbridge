<?php
// Read a question file with Moodle's own importer classes and print what it understood as JSON.
// Usage: php moodle_import.php MOODLE/public gift|xml FILE
// Only the importers and the XML parser are Moodle's; the functions below stand in for the rest of it.
error_reporting(E_ALL & ~E_DEPRECATED);
define('MOODLE_INTERNAL', true);
define('FORMAT_MOODLE', '0'); define('FORMAT_HTML', '1'); define('FORMAT_PLAIN', '2'); define('FORMAT_WIKI', '3'); define('FORMAT_MARKDOWN', '4');
foreach (['PARAM_TEXT','PARAM_FILE','PARAM_TAG','DEBUG_DEVELOPER'] as $c) { define($c, $c); }
[$_, $moodle, $kind, $file] = $argv;
$CFG = new stdClass; $CFG->libdir = "$moodle/lib"; $CFG->dirroot = $moodle; $USER = new stdClass; $OUTPUT = null;
function get_string($id, $c='', $a=null) { return "[[$id]]" . ($a ? ' ' . json_encode($a) : ''); }
function get_config($p, $n=null) { return '1'; }
function clean_param($v, $t) { return $v; }
function shorten_text($t, $n) { return mb_substr($t, 0, $n); }
function debugging($m, $l=null) { fwrite(STDERR, "debugging: $m\n"); }
class core_text { static function strlen($s) { return mb_strlen($s); } }
class core_tag_tag { static function is_enabled($a,$b) { return true; } }
class question_bank { static function get_all_qtypes() { return []; } }
spl_autoload_register(function($c) use ($moodle) {
  foreach (["core\\"] as $p) if (str_starts_with($c, $p)) { $f = "$moodle/lib/classes/" . str_replace("\\", "/", substr($c, strlen($p))) . ".php"; if (is_file($f)) require $f; }
});
require "$moodle/question/format.php";
if ($kind === 'gift') { require "$moodle/question/format/gift/format.php"; $base = 'qformat_gift'; }
else { require "$moodle/lib/xmlize.php"; require "$moodle/question/format/xml/format.php"; $base = 'qformat_xml'; }
eval("class importer extends $base {
  public \$errors = [];
  protected function error(\$m, \$t='', \$q='') { \$this->errors[] = \$m; }
  public function go(\$lines) { return \$this->readquestions(\$lines); }
}");
$q = new importer;
$out = $q->go(file($file));
$t = fn($x) => is_array($x) ? ($x['text'] ?? null) : $x;
$rows = [];
foreach ($out as $o) {
  if ($o->qtype === 'category') continue;
  $r = ['qtype'=>$o->qtype, 'name'=>$o->name, 'stem'=>$t($o->questiontext), 'idnumber'=>$o->idnumber ?? null, 'tags'=>$o->tags ?? [], 'general'=>$t($o->generalfeedback ?? '')];
  foreach (['single','correctanswer','usecase','defaultmark'] as $k) if (isset($o->$k)) $r[$k] = $o->$k;
  if (isset($o->answer) && is_array($o->answer)) { $r['answers'] = array_map($t, array_values($o->answer)); $r['fractions'] = array_map('floatval', array_values($o->fraction)); $r['feedback'] = array_map($t, array_values($o->feedback ?? [])); }
  if (isset($o->tolerance)) $r['tolerance'] = array_values($o->tolerance);
  if (isset($o->subquestions)) { $r['prompts'] = array_map($t, array_values($o->subquestions)); $r['matches'] = array_map($t, array_values($o->subanswers)); }
  foreach (['feedbacktrue','feedbackfalse','correctfeedback','incorrectfeedback'] as $k) if (isset($o->$k)) $r[$k] = $t($o->$k);
  $rows[] = $r;
}
echo json_encode(['questions'=>$rows, 'errors'=>$q->errors], JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
