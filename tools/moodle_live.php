<?php
// Import question files into a real, installed Moodle and print, as JSON, what is in its question bank afterwards.
// Usage: php moodle_live.php MOODLE_FOLDER FILE.xml|FILE.gift ...   (a throw-away site: it adds a course for every file)
// Each question is also answered once in Moodle's question engine with the answer Moodle itself calls right.
define('CLI_SCRIPT', true);
require($argv[1] . '/config.php');
require_once($CFG->libdir . '/questionlib.php');
require_once($CFG->dirroot . '/question/format.php');
require_once($CFG->dirroot . '/question/engine/lib.php');
require_once($CFG->dirroot . '/course/lib.php');
\core\session\manager::set_user(get_admin());
raise_memory_limit(MEMORY_HUGE);

$report = [];
foreach (array_slice($argv, 2) as $n => $file) {
    $kind = str_ends_with($file, '.xml') ? 'xml' : 'gift';
    require_once("$CFG->dirroot/question/format/$kind/format.php");
    $course = create_course((object)['fullname' => "Check $n", 'shortname' => uniqid('check'), 'category' => 1]);
    $bank = \core_question\local\bank\question_bank_helper::create_default_open_instance($course, 'Bank');
    $context = \context_module::instance($bank->id);

    $class = "qformat_$kind";
    $format = new $class();
    $format->setCategory(question_get_default_category($context->id, true));
    $format->setContexts([$context]);
    $format->setCourse($course);
    $format->setFilename($file);
    $format->setMatchgrades('error');   // the default of Moodle's import form
    $format->setCatfromfile(false);
    $format->setContextfromfile(false);
    $format->setStoponerror(false);
    $format->displayprogress = false;
    ob_start();
    try {
        $format->importpreprocess();
        $done = $format->importprocess();
    } catch (Throwable $e) {
        $done = false;
        echo get_class($e) . ': ' . $e->getMessage() . ' ' . basename($e->getFile()) . ':' . $e->getLine() . ' ' . ($e->debuginfo ?? '');
    }
    $said = trim(html_entity_decode(strip_tags(ob_get_clean())));

    $rows = [];
    foreach ($format->questionids ?? [] as $id) {
        $q = question_bank::load_question($id);
        $row = ['idnumber' => $q->idnumber, 'qtype' => $q->get_type_name(), 'stem' => $q->questiontext, 'general' => $q->generalfeedback];
        $row['points'] = (float)$q->defaultmark;
        if (isset($q->answers)) {
            foreach ($q->answers as $a) {
                $row['answers'][] = [$a->answer, round((float)$a->fraction, 4), $a->feedback];
            }
        }
        $row['single'] = $q instanceof qtype_multichoice_single_question;
        // pictures and other files: Moodle keeps them per text, under the number of the question, answer or pair
        $places = ['answer' => array_keys($q->answers ?? []), 'subquestion' => array_keys($q->stems ?? [])];
        $places['answerfeedback'] = [...$places['answer'], $q->trueanswerid ?? 0, $q->falseanswerid ?? 0];
        foreach ($DB->get_records_select('files', "contextid = ? AND filename <> '.'", [$q->contextid]) as $f) {
            if (in_array($f->itemid, $places[$f->filearea] ?? [$q->id])) {
                $row['files'][] = [$f->filearea, ltrim($f->filepath . $f->filename, '/'), $f->contenthash];
            }
        }
        // answer it
        $usage = question_engine::make_questions_usage_by_activity('core_question_preview', $context);
        $usage->set_preferred_behaviour('deferredfeedback');
        $slot = $usage->add_question($q, 1);
        $usage->start_question($slot);
        $right = $usage->get_correct_response($slot);
        $row['mark'] = null;
        if ($right) {
            $usage->process_action($slot, $right);
            $usage->finish_question($slot);
            $row['mark'] = $usage->get_question_mark($slot);
        }
        $rows[] = $row;
    }
    $report[] = ['file' => $file, 'done' => (bool)$done, 'said' => $said, 'questions' => $rows];
}
echo "\n@@@" . json_encode($report, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE | JSON_THROW_ON_ERROR);
