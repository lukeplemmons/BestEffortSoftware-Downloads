"""Exercise one core workflow in each published portable desktop payload."""
from pathlib import Path
import argparse
import hashlib
import os
import platform
import subprocess
import tempfile
import zipfile

TESTS = {
    'BEAccounting': ('''
import org.besteffort.beaccounting.config.AccountingPreferences;
import org.besteffort.beaccounting.service.AccountingServices;
import org.besteffort.beaccounting.developer.JournalEntryServiceSmokeTest;
import org.besteffort.bedatabaselibrary.orm.config.*;
''', '''
var config = new DatabaseConfiguration();
config.setMode(DatabaseMode.DERBY_EMBEDDED);
config.setEmbeddedDirectory(root.toString());
config.setDatabaseName("ledger");
var prefs = new AccountingPreferences();
prefs.setDatabaseConfiguration(config);
AccountingServices.init(prefs, null);
try {
    var output = new java.io.ByteArrayOutputStream();
    var console = System.out;
    try (var captured = new java.io.PrintStream(output, true, java.nio.charset.StandardCharsets.UTF_8)) {
        System.setOut(captured);
        JournalEntryServiceSmokeTest.run();
    } finally { System.setOut(console); }
    require(output.toString(java.nio.charset.StandardCharsets.UTF_8).contains("Smoke Test — PASSED"));
} finally { AccountingServices.getInstance().shutdown(); }
'''),
    'BEAppDesigner': ('''
package org.besteffort.appdesign;
import org.besteffort.appdesign.Models.Design;
import org.besteffort.databasedesign.DatabaseModels;
''', '''
var inventory = DatabaseModels.read(app.resolve("samples/Inventory.beapp"), Design.class);
var editable = root.resolve("Inventory copy.beapp");
DatabaseModels.save(editable, inventory);
var reopened = DatabaseModels.read(editable, Design.class);
var output = Files.createDirectory(root.resolve("export"));
Exporter.export(reopened, output, Exporter.Target.FXML);
require(Files.exists(output.resolve("pom.xml")));
try (var tree = Files.walk(output)) {
    require(tree.anyMatch(path -> path.toString().endsWith(".fxml")));
}
'''),
    'BECatalog': ('''
package org.besteffort.becatalog;
import org.besteffort.becataloglibrary.*;
''', '''
var box = CatalogStorage.box("317", "Workshop fixtures", "#123456");
var item = new CatalogItem();
item.title = "Fixture clamp";
String id;
try (var db = new CatalogDatabase(root)) {
    db.save(null, box, "");
    CatalogStorage.assign(item, box);
    id = db.save(null, item, "").id();
}
try (var db = new CatalogDatabase(root)) {
    var rows = db.items();
    var read = CatalogItem.parse(rows.stream().filter(row -> row.id().equals(id)).findFirst().orElseThrow().body());
    require(read.title.equals("Fixture clamp"));
    require(CatalogStorage.boxId(read).equals(box.catalogId));
}
'''),
    'BEClassCommandDesigner': ('''
package org.besteffort.classcommands;
import com.google.gson.Gson;
''', '''
var model = new CommandModel();
model.className = "FixtureCommand";
model.start = 1;
model.steps.add(new CommandModel.Step(1, CommandModel.Kind.CODE, "Write result",
    "System.setProperty(\\"workflow.fixture\\", \\"ran\\");", 0, 0, 2, null, List.of()));
model.steps.add(new CommandModel.Step(2, CommandModel.Kind.END, "Exit", "", 0, 0, null, null, List.of()));
var gson = new Gson();
var flow = Files.writeString(root.resolve("fixture.becommand"), gson.toJson(model));
var reopened = gson.fromJson(Files.readString(flow), CommandModel.class);
var source = Files.writeString(root.resolve("FixtureCommand.java"), reopened.source());
require(javax.tools.ToolProvider.getSystemJavaCompiler().run(null, null, null, "-d", root.toString(), source.toString()) == 0);
try (var loader = new java.net.URLClassLoader(new java.net.URL[]{root.toUri().toURL()})) {
    var type = loader.loadClass("FixtureCommand");
    type.getMethod("run").invoke(type.getConstructor().newInstance());
}
require("ran".equals(System.getProperty("workflow.fixture")));
'''),
    'BECoach': ('''
package org.besteffort.becoach;
''', '''
var file = root.resolve("coach.json");
var store = new CoachStore(file);
var team = CoachStore.record();
for (String field : List.of("address", "email", "phone", "notes")) team.addProperty(field, "");
team.addProperty("name", "Fixture Falcons");
store.put("teams", team);
var restored = new CoachStore(file);
require(restored.export().contains("Fixture Falcons"));
var imported = new CoachStore(root.resolve("import.json"));
imported.replace(restored.export());
require(imported.export().equals(restored.export()));
'''),
    'BECodeFormatter': ('''
package org.besteffort.becodeformatter;
''', '''
var source = Files.writeString(root.resolve("Demo.java"), "class Demo{void go(){return;}}\\r\\n");
byte[] original = Files.readAllBytes(source);
var options = new JavaFormatter.Settings("", "", "", "", "", FormattingRules.defaults());
var session = new FormatSession(root.resolve("history"));
var changes = session.preview(source, options);
require(session.apply(source, changes) == 1);
require(!Arrays.equals(original, Files.readAllBytes(source)));
new FormatSession(root.resolve("history")).undo();
require(Arrays.equals(original, Files.readAllBytes(source)));
'''),
    'BEDataExport': ('''
import org.besteffort.bedataexportlibrary.*;
import static org.besteffort.bedataexportlibrary.ExportDefinition.*;
''', '''
var field = new Field("label", Source.ARRAY, "0", 0, Align.LEFT, " ", true);
var definition = new ExportDefinition(1, "fixture", 1, "Fixture", Format.DELIMITED, ",", "UTF-8", "\\r\\n",
    List.of(new Section("items", Scope.ROWS, List.of(field))));
var definitionFile = root.resolve("fixture.beexport.json");
DefinitionStore.save(definitionFile, definition);
var engine = new ExportEngine();
var preview = engine.preview(DefinitionStore.load(definitionFile), new ExportData(List.of(ExportData.Row.array("part, one")), Map.of()));
var destination = root.resolve("result.csv");
engine.write(destination, preview);
require(Files.readString(destination).equals("\\"part, one\\"\\r\\n"));
'''),
    'BEDataImport': ('''
import org.besteffort.bedataimportlibrary.*;
import static org.besteffort.bedataimportlibrary.ImportDefinition.*;
''', '''
var csv = Files.writeString(root.resolve("fixture.csv"), "Name,Qty\\r\\n\\"Part, A\\",12\\r\\n");
var definition = new ImportDefinition(1,"stock",1,"Stock",Format.DELIMITED,"UTF-8",",",0,true,2,
    List.of("Name","Qty"), List.of(new Field("name",0,0,1,Type.TEXT,true,null,".",""),
    new Field("qty",1,1,2,Type.INTEGER,true,null,".","")));
var profile = root.resolve("fixture.beimport.json");
DefinitionStore.save(profile, definition);
var preview = new ImportEngine().preview(csv, DefinitionStore.load(profile));
require(preview.valid() && preview.rows().size() == 1);
require(preview.rows().getFirst().values().equals(Map.of("name","Part, A","qty","12")));
var db = root.resolve("staging.db");
var staging = new SqliteStagingStore(db);
var batch = staging.commit(preview,"Inventory",true);
var reopened = new SqliteStagingStore(db);
require(reopened.history().size()==1);
require(reopened.rows(batch.id()).getFirst().values().equals(preview.rows().getFirst().values()));
Files.writeString(csv, "Name,Qty\\nPart,bad\\n");
require(!new ImportEngine().preview(csv, definition).valid());
'''),
    'BEDatabaseDesigner': ('''
import org.besteffort.databasedesign.DatabaseModels;
import static org.besteffort.databasedesign.DatabaseModels.*;
''', '''
var schema = new Schema();
var pk = new Column("id", SqlType.INTEGER, true, true);
schema.tables.add(new Table("category", List.of(pk), List.of()));
schema.tables.add(new Table("item", List.of(pk,new Column("category_id", SqlType.INTEGER,true,false)),
    List.of(new Reference("category_id","category","id"))));
Path project = root.resolve("fixture.bedb");
DatabaseModels.save(project, schema);
var restored = DatabaseModels.read(project, Schema.class);
require(restored.tables.equals(schema.tables));
Path sql = root.resolve("fixture.sql");
DatabaseModels.write(sql, restored.sql());
require(Files.readString(sql).contains("FOREIGN KEY (\\"category_id\\") REFERENCES \\"category\\" (\\"id\\")"));
'''),
    'BEDeveloperWorkspace': ('''
import org.besteffort.bedeveloperworkspace.*;
''', '''
var source = Files.createDirectory(root.resolve("Fixture Project"));
var original = Files.writeString(source.resolve("Example.java"), "class Example {}");
var archive = root.resolve("backup.zip");
OfflineBackup.create(archive, Map.of("project",source), true, BackupVerification.DEFAULT_LIMIT);
var dest = root.resolve("restored");
StagedRestore.restore(archive, dest, BackupVerification.DEFAULT_LIMIT);
require(Files.mismatch(original, dest.resolve("project/Example.java")) == -1);
'''),
    'BEPublisher': ('''
import org.besteffort.bepagelayoutlibrary.*;
import static org.besteffort.bepagelayoutlibrary.Publication.*;
''', '''
var page = new Page("first",612,792,List.of(new Frame("heading",Kind.TEXT,40,40,500,50,"Fixture newsletter",16,"")),"");
var doc = new Publication(3,"Fixture publication",List.of(page),Map.of(),List.of(),1);
var file = root.resolve("fixture.bepub");
var io = new PublicationIO();
io.write(file,doc);
var read = io.read(file);
require(read.title().equals(doc.title()));
var pdf = root.resolve("proof.pdf");
new PublicationRenderer().export(pdf,read,List.of(0),new PublicationPrint.Options(false,false));
try (var proof = org.apache.pdfbox.Loader.loadPDF(pdf.toFile())) {
    require(proof.getNumberOfPages()==1);
    require(new org.apache.pdfbox.text.PDFTextStripper().getText(proof).contains("Fixture newsletter"));
}
'''),
    'BEUltimateFiler': ('''
import org.besteffort.befilepanellibrary.files.BatchRenameService;
import static org.besteffort.befilepanellibrary.files.BatchRenameService.*;
''', '''
var source = Files.writeString(root.resolve("draft.txt"),"fixture file");
var options = new Options("draft","ready","","",LetterCase.UNCHANGED,true,false,1,2);
var service = new BatchRenameService();
var preview = service.preview(List.of(source),options);
require(preview.size()==1 && preview.getFirst().ready() && Files.exists(source));
var done = service.apply(preview,()->false,status->{});
require(done.completed().size()==1 && !Files.exists(source));
require(Files.readString(root.resolve("ready.txt")).equals("fixture file"));
service.apply(service.reverse(done.completed()),()->false,status->{});
require(Files.readString(source).equals("fixture file"));
'''),
    'BEVideoProject': ('''
import org.besteffort.bevideoprojectlibrary.media.ProjectMediaService;
import org.besteffort.bevideoprojectlibrary.setup.NewVideoProjectService;
import java.time.Instant;
import java.sql.DriverManager;
import javax.sql.DataSource;
import org.besteffort.bedatabaselibrary.orm.session.Session;
import org.besteffort.bedatabaselibrary.orm.relation.RelationshipRegistry;
import org.besteffort.bedatabaselibrary.orm.repository.RepositoryRegistry;
''', '''
var cameraA = Files.write(root.resolve("Camera A.mp4"),new byte[]{7,4,3});
var relocated = Files.createDirectory(root.resolve("Moved clips")).resolve("Camera A.mp4");
Files.copy(cameraA, relocated);
var fingerprint = ProjectMediaService.fingerprint(cameraA);
require(fingerprint.bytes()==3 && fingerprint.equals(ProjectMediaService.fingerprint(relocated)));
var reference = Instant.parse("2026-11-30T18:00:00Z");
long offset = NewVideoProjectService.offset(reference, reference.plusMillis(1250));
require(offset == -1250L);
String url = "jdbc:derby:" + root.resolve("project-db");
try (var connection = DriverManager.getConnection(url+";create=true");
     var statement = connection.createStatement()) {
    statement.executeUpdate("CREATE TABLE VIDEO_PROJECT_VIDEO (ID BIGINT, PROJECT_ID BIGINT, VIDEO_PATH VARCHAR(1024))");
    try (var insert = connection.prepareStatement("INSERT INTO VIDEO_PROJECT_VIDEO VALUES (7, 1, ?)")) {
        insert.setString(1,cameraA.toString());
        insert.executeUpdate();
    }
}
var source = new ProjectMediaService.Source(7,1,"First base",offset,cameraA.toString(),"Available");
DataSource data = (DataSource)java.lang.reflect.Proxy.newProxyInstance(WorkflowCheck.class.getClassLoader(),
    new Class<?>[]{DataSource.class}, (proxy, method, args2) -> {
        if (method.getName().equals("getConnection")) return DriverManager.getConnection(url);
        throw new UnsupportedOperationException(method.getName());
    });
var service = new ProjectMediaService(() -> new Session(new RepositoryRegistry(),new RelationshipRegistry(),data));
var proposal = service.prepare(source,relocated);
require(proposal.identical());
var linked = service.relink(proposal,false);
try (var connection = DriverManager.getConnection(url);
     var statement = connection.createStatement();
     var rows = statement.executeQuery("SELECT VIDEO_PATH FROM VIDEO_PROJECT_VIDEO WHERE ID=7")) {
    require(rows.next() && rows.getString(1).equals(linked.path()));
    require(Files.isSameFile(Path.of(rows.getString(1)),relocated));
}
try (var connection = DriverManager.getConnection(url+";shutdown=true")) {
    throw new AssertionError("Expected Derby database shutdown");
} catch (java.sql.SQLException expected) {
    require("08006".equals(expected.getSQLState()));
}
'''),
    'BEWargame': ('''
import org.besteffort.bewargame.ReplayTool;
''', '''
var replay = root.resolve("fixture.bewar").toString();
ReplayTool.main(new String[]{"record",replay});
require(Files.size(Path.of(replay))>0);
ReplayTool.main(new String[]{"verify",replay});
'''),
    'BEWoodworkingDesigner': ('''
package org.besteffort.wooddesigner;
import org.besteffort.woodworking.*;
import org.besteffort.construction.ShopCutListFile;
''', '''
var cabinet = new BoxAssembly(24,18,12,.75,WoodModel.Joint.BUTT,12).withoutBoard("Back");
var target = root.resolve("cabinet.bewoodcutlist");
var blankData = WorkshopCutListExport.data(cabinet,15,Map.of());
require(blankData.items().size()==5);
WorkshopCutListExport.save(target,cabinet,15,Map.of());
try (var stream = Files.newInputStream(target)) {
    require(ShopCutListFile.read(stream).equals(blankData));
}
'''),
}

BASE = ('https://github.com/lukeplemmons/BestEffortSoftware-Downloads/releases/download/'
        'v2026.11.30-portable-preview.2/')
PLATFORMS = {'Windows': 'win', 'Linux': 'linux'}

def command(arguments, **kwargs):
    subprocess.run([str(arg) for arg in arguments], check=True, timeout=95, **kwargs)

def test(name, app, temp):
    imports, body = TESTS[name]
    package = next((line.split()[1].rstrip(';') for line in imports.splitlines() if line.startswith('package ')), '')
    source = temp/'WorkflowCheck.java'
    source.write_text(imports + '''
import java.nio.file.*;
import java.util.*;
public class WorkflowCheck {
    private static void require(boolean okay) {
        if (!okay) throw new AssertionError("Workflow output differs from expected result");
    }
    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]);
        Path app = Path.of(args[1]);
''' + body + '\n    }\n}\n', encoding='utf-8')
    system = platform.system()
    classifier = PLATFORMS.get(system) or ('mac-aarch64' if platform.machine() == 'arm64' else 'mac')
    fx = app/'javafx'/classifier
    dependencies = [fx, '--add-modules', 'ALL-MODULE-PATH', '-cp']
    libs = str(app/'lib') + os.sep + '*'
    command(['javac','-encoding','UTF-8','--module-path',*dependencies,libs,'-d',temp,source])
    profile = temp/'fresh home'
    profile.mkdir()
    data = temp/'workflow data'
    data.mkdir()
    entry = (package+'.' if package else '')+'WorkflowCheck'
    env = dict(os.environ, HOME=str(profile), USERPROFILE=str(profile), APPDATA=str(profile), LOCALAPPDATA=str(profile))
    command(['java',f'-Duser.home={profile}',f'-Djava.io.tmpdir={temp}','--enable-native-access=ALL-UNNAMED',
             '--module-path',*dependencies,libs+os.pathsep+str(temp),entry,data,app], cwd=temp, env=env)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--local', type=Path)
    parser.add_argument('--group', type=int, choices=range(3))
    parser.add_argument('names', nargs='*')
    args = parser.parse_args()
    apps = args.names or list(TESTS)
    if args.group is not None:
        apps = apps[args.group::3]
    failed = []
    with tempfile.TemporaryDirectory(prefix='BE workflow ', ignore_cleanup_errors=True) as folder:
        root = Path(folder)
        sums = root/'checksums'
        if args.local is None:
            command(['curl', '-fsSL', '--retry', '3', BASE+'PORTABLE-R2-SHA256SUMS', '-o', sums])
            expected = {name: sha for sha, name in map(str.split, sums.read_text().splitlines())}
        for name in apps:
            try:
                with tempfile.TemporaryDirectory(dir=root, ignore_cleanup_errors=True) as fixture:
                    temp = Path(fixture)
                    pkg = f'{name}-portable-2026-11-30'
                    if args.local is not None:
                        app = args.local.resolve()/pkg
                    else:
                        asset = pkg+'-r2.zip'
                        archive = temp/asset
                        command(['curl','-fsSL','--retry','3',BASE+asset,'-o',archive])
                        with archive.open('rb') as stream:
                            if hashlib.file_digest(stream,'sha256').hexdigest() != expected[asset]:
                                raise ValueError('Artifact SHA-256 mismatch')
                        with zipfile.ZipFile(archive) as z:
                            z.extractall(temp)
                        app = temp/pkg
                    test(name,app,temp)
                    print('WORKFLOW PASS',name,flush=True)
            except Exception as error:
                print('WORKFLOW FAIL',name,error,flush=True)
                failed.append(name)
    if failed:
        raise SystemExit('Workflow checks failed: '+', '.join(failed))

if __name__ == '__main__':
    main()
