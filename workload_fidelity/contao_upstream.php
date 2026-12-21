<?php
// Differential test only. Load four original Contao files without editing them.
// Adapt framework services and the selected row projection, not navigation decisions.
namespace Symfony\Component\Security\Core\Authentication\Token {
    interface TokenInterface {}
}
namespace Symfony\Component\Security\Core\Authorization\Voter {
    interface CacheableVoterInterface {}
    interface VoterInterface {
        const ACCESS_ABSTAIN = 0, ACCESS_DENIED = -1, ACCESS_GRANTED = 1;
    }
}
namespace Contao\CoreBundle\Security {
    class ContaoCorePermissions { const MEMBER_IN_GROUPS = 'member_in_groups'; }
}
namespace Contao {
use Contao\CoreBundle\Security\Voter\MemberGroupVoter;
use Symfony\Component\Security\Core\Authentication\Token\TokenInterface;

error_reporting(E_ALL);
set_error_handler(static function ($severity, $message) { throw new \ErrorException($message); });

class Frontend {
    public function __get($name) { return null; }
}
class StringUtil {
    static function deserialize($v, $force) { return $v; } // fixture uses arrays
    static function specialchars($v) { return $v; }
    static function ampersand($v) { return $v; }
}
class Date { static function floorToMinute() { return 1700000040; } }
class Environment { static function get($key) { return '/'; } }
class Config { static function get($key) { return ''; } }
class FrontendUser { public function __construct(public array $groups) {} }
class FrontendTemplate {
    public $pid, $type, $cssID, $level, $module, $items;
    function parse() { return $this->items; }
}
class System implements TokenInterface {
    static $services;
    function __construct(private $user) {}
    static function getContainer() { return self::$services; }
    function get($id) { return $this; }
    function getUser() { return $this->user; }
    function isPreviewMode() { return false; }
    function getUnroutableTypes() { return []; }
    function generate($page) { return '/'.$page->id; }
    function isGranted($attr, $subject = null) {
        if ($attr === 'ROLE_MEMBER') return $this->user instanceof FrontendUser;
        return (new MemberGroupVoter)->vote($this, $subject, [$attr]) === 1;
    }
}
class Database {
    static $db, $visited;
    static function getInstance() { return new self; }
    private $statement, $result;
    function prepare($sql) {
        // The complete SQL including EXISTS, WHERE and ORDER BY comes from Module.php.
        $this->statement = self::$db->prepare($sql);
        return $this;
    }
    function execute($id) {
        self::$visited[] = Model::$pages[$id]->key;
        $this->statement->bindValue(1, $id, SQLITE3_INTEGER);
        $this->result = $this->statement->execute();
        return $this;
    }
    function fetchAllAssoc() {
        $rows = [];
        while ($row = $this->result->fetchArray(SQLITE3_ASSOC)) $rows[] = $row;
        return $rows;
    }
}
class Model {
    static $pages;
    function __construct(private array $data) {}
    function __get($key) { return $this->data[$key] ?? null; }
    function __set($key, $value) { $this->data[$key] = $value; }
    function preventSaving() {}
    static function findById($id) { return self::$pages[$id] ?? null; }
    static function findMultipleByIds($ids) { return array_map(self::findById(...), $ids); }
    static function createCollection($pages, $table) {
        return new class($pages) {
            private $pos = -1;
            function __construct(private $pages) {}
            function next() { return isset($this->pages[++$this->pos]); }
            function __get($key) { return $this->pages[$this->pos]->$key; }
        };
    }
}

foreach ([
    'src/Security/Voter/MemberGroupVoter.php'=>'34c63b98caf1556d71a67999de957f758453e66198c5e2dfc7ea6c784bc831ba',
    'contao/models/PageModel.php'=>'1fce5c94cecc81c6a5120e4a611406c56e826525a66855c00779b235f4e090b0',
    'contao/modules/Module.php'=>'f6840fa36d5723de60322760fee792c99faea27b71ff49559b2107c14bd3e559',
    'contao/modules/ModuleNavigation.php'=>'87bdb003145b48fec2774e71efc343451f3c73b9750a800eeda0c4eb0380c605',
] as $path=>$sha) {
    $file = $argv[1].'/core-bundle/'.$path;
    if (hash_file('sha256', $file) !== $sha) throw new \Exception("Unbound source: $path");
    require $file;
}
class TestMenu extends ModuleNavigation {
    public function __construct($start, $input) {
        $this->Template = new \stdClass;
        $this->defineRoot = true;
        $this->rootPage = $start;
        $this->showLevel = $input['max_level'];
        $this->showProtected = $input['show_protected'];
        $this->hardLimit = true;
        $this->showHidden = false;
    }
    function run() {
        $this->compile();
        return $this->Template->items;
    }
    protected function compileNavigationRow(PageModel $current, PageModel $page, $items, $href) {
        return [$page, $items];
    }
}
function flatten($items, $level = 1) {
    foreach ($items ?: [] as [$page, $children]) {
        yield ['page'=>$page->key, 'parent'=>$page->parent_id, 'title'=>$page->title,
               'level'=>$level, 'protected'=>$page->protected];
        yield from flatten($children, $level + 1);
    }
}
function groupIds($names) {
    // Bijection from the benchmark's symbolic groups to real numeric IDs.
    $groups = ['staff'=>101,'partner'=>102,'editor'=>103,'admin'=>104,'-1'=>-1];
    return array_map(static fn ($key) => $groups[$key], $names);
}

$dir = $argv[2];
$fixture = json_decode(file_get_contents("$dir/jac/dataset/fixture.json"), true, flags: JSON_THROW_ON_ERROR);
$ops = json_decode(file_get_contents("$dir/operations.json"), true, flags: JSON_THROW_ON_ERROR);
$GLOBALS['TL_LANG']['MSC']['skipNavigation'] = 'skip';
$db = Database::$db = new \SQLite3(':memory:');
$db->enableExceptions(true);
$db->exec('CREATE TABLE tl_page(id INTEGER PRIMARY KEY,pid INTEGER,type TEXT,sorting INTEGER,hide INTEGER,published INTEGER,start TEXT,stop TEXT)');
$db->exec('CREATE INDEX by_parent ON tl_page(pid,sorting)');
$ids = [''=>0];
foreach ($fixture['nodes'] as $node) $ids[$node['id']] = count($ids);
$records = [];
foreach ($fixture['nodes'] as $node) {
    $p = $node['fields'];
    $id = $ids[$p['key']];
    $pid = $ids[$p['parent_id']];
    $type = $pid ? 'regular' : 'root';
    $p['groups'] = groupIds($p['groups']);
    $records[$id] = $p + ['id'=>$id,'pid'=>$pid,'type'=>$type,'protected'=>$p['restricted'],
                        'guests'=>$p['guest_only'],'fallback'=>true,'start'=>'','stop'=>''];
    $stmt = $db->prepare("INSERT INTO tl_page VALUES(?,?,?,?,?,?,'','')");
    foreach ([$id,$pid,$type,$p['position'],(int)$p['hidden'],(int)$p['published']] as $i=>$v)
        $stmt->bindValue($i+1, $v, is_int($v) ? SQLITE3_INTEGER : SQLITE3_TEXT);
    $stmt->execute();
}
foreach ($ops as $op) {
    Model::$pages = [];
    foreach ($records as $id=>$p) Model::$pages[$id] = new PageModel($p);
    $b = $op['body'];
    $objPage = Model::$pages[$ids['root']];
    Database::$visited = [];
    System::$services = new System($b['member'] ? new FrontendUser(groupIds($b['group_ids'])) : null);
    $menu = new TestMenu($ids[$op['target_key']], $b);
    $rows = iterator_to_array(flatten($menu->run()), false);
    echo json_encode(['op'=>$op['op_id'], 'rows'=>$rows, 'parents'=>Database::$visited], JSON_THROW_ON_ERROR)."\n";
}
}
