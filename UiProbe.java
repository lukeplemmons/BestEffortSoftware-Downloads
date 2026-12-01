import javafx.application.Platform;
import javafx.scene.*;
import javafx.scene.control.*;
import javafx.stage.*;
import java.nio.file.*;
import java.util.*;

public class UiProbe {
    public static void premain(String output) {
        try {
            Class.forName("javafx.stage.Stage", false, UiProbe.class.getClassLoader());
        } catch (ClassNotFoundException | LinkageError unavailable) {
            return; // Outer bootstrap JVM
        }
        try {
            Class.forName("FxInventory").getMethod("start", String.class).invoke(null, output);
        } catch (ReflectiveOperationException failure) {
            throw new IllegalStateException(failure);
        }
    }
}

class FxInventory {
    public static void start(String output) {
        Thread probe = new Thread(() -> {
            for (;;) {
                try {
                    Thread.sleep(600);
                    Platform.runLater(() -> capture(output));
                } catch (IllegalStateException notStarted) {
                    // JavaFX is still initializing.
                } catch (InterruptedException stopped) {
                    return;
                }
            }
        }, "ui-verification");
        probe.setDaemon(true);
        probe.start();
    }

    private record Action(String kind, String name) {}
    private static final Map<String, Action> ACTIONS = Map.ofEntries(
        Map.entry("BEAccounting", new Action("button", "General Journal")),
        Map.entry("BEAppDesigner", new Action("menu", "Preview Application")),
        Map.entry("BECatalog", new Action("menu", "Add item")),
        Map.entry("BEClassCommandDesigner", new Action("button", "Class and Method")),
        Map.entry("BECoach", new Action("button", "Roster")),
        Map.entry("BECodeFormatter", new Action("tab", "Comment settings")),
        Map.entry("BEDataExport", new Action("tab", "Runtime data")),
        Map.entry("BEDataImport", new Action("tab", "Import history")),
        Map.entry("BEDatabaseDesigner", new Action("tab", "SQL Preview")),
        Map.entry("BEDeveloperWorkspace", new Action("tab", "Suite maintenance")),
        Map.entry("BEPublisher", new Action("button", "Preflight")),
        Map.entry("BEUltimateFiler", new Action("button", "Daily to-do window")),
        Map.entry("BEVideoProject", new Action("tab", "Sport Profiles")),
        Map.entry("BEWargame", new Action("tab", "Objectives")),
        Map.entry("BEWoodworkingDesigner", new Action("menu", "About BEWoodworkingDesigner"))
    );
    private static Action action;
    private static List<String> before;
    private static long started;
    private static boolean complete;
    private static boolean submitted;
    private static boolean selectedSql;
    private static final String FIXTURE_ITEM = "Portable UI verification item";
    private static final String FIXTURE_TABLE = "portable_ui_fixture";

    private static <T> List<T> nodes(Node node, Class<T> type) {
        var found = new ArrayList<T>();
        if (type.isInstance(node)) found.add(type.cast(node));
        if (node instanceof Parent parent)
            for (var child : parent.getChildrenUnmodifiable()) found.addAll(nodes(child, type));
        return found;
    }

    private static boolean finishForm(String app, List<Stage> windows) {
        boolean catalog = app.equals("BECatalog");
        boolean command = app.equals("BEClassCommandDesigner");
        if (!submitted) {
            String title = catalog ? "Add catalog item" : command ? "Class and Method" : "Add Table";
            for (Stage stage : windows) {
                if (!stage.getTitle().equals(title)
                        || !(stage.getScene().getRoot() instanceof DialogPane dialog)) continue;
                TextField field;
                if (catalog) {
                    field = nodes(dialog, javafx.scene.layout.GridPane.class).stream()
                        .flatMap(grid -> grid.getChildren().stream())
                        .filter(node -> node instanceof TextField
                            && Integer.valueOf(1).equals(javafx.scene.layout.GridPane.getColumnIndex(node))
                            && (javafx.scene.layout.GridPane.getRowIndex(node) == null
                                || javafx.scene.layout.GridPane.getRowIndex(node) == 0))
                        .map(TextField.class::cast).findFirst().orElseThrow();
                } else {
                    field = nodes(dialog, TextField.class).getFirst();
                }
                field.setText(catalog ? FIXTURE_ITEM : command ? "PortableUiCommand" : FIXTURE_TABLE);
                var button = (ButtonBase) dialog.lookupButton(ButtonType.OK);
                if (button.isDisabled()) return false;
                submitted = true;
                button.fire();
                return false;
            }
        } else {
            for (Stage stage : windows) {
                Parent root = stage.getScene().getRoot();
                if (catalog) {
                    for (var table : nodes(root, TableView.class)) {
                        if (table.getItems().toString().contains(FIXTURE_ITEM)) return true;
                    }
                } else if (command) {
                    if (stage.getTitle().contains("PortableUiCommand")) return true;
                } else {
                    if (!selectedSql) {
                        Runnable navigate = find(root, new Action("tab", "SQL Preview"));
                        if (navigate != null) {
                            navigate.run();
                            complete = false;
                            selectedSql = true;
                        }
                    }
                    for (var text : nodes(root, TextArea.class)) {
                        if (text.getText().contains("CREATE TABLE \"" + FIXTURE_TABLE + "\"")) return true;
                    }
                }
            }
        }
        return false;
    }

    private static String label(String value) {
        return value == null ? "" : value.replace("_", "").replace("…", "").strip();
    }

    private static Runnable menuAction(MenuItem item, String name) {
        if (!item.isVisible() || item.isDisable()) return null;
        if (item instanceof Menu menu) {
            for (var child : menu.getItems()) {
                Runnable match = menuAction(child, name);
                if (match != null) return match;
            }
        } else if (label(item.getText()).equals(name)) return item::fire;
        return null;
    }

    private static Runnable find(Node node, Action requested) {
        if (!node.isVisible() || node.isDisabled()) return null;
        if (requested.kind().equals("menu")) {
            List<? extends MenuItem> items = node instanceof MenuBar bar ? bar.getMenus()
                    : node instanceof MenuButton button ? button.getItems() : List.of();
            for (var item : items) {
                Runnable match = menuAction(item, requested.name());
                if (match != null) return match;
            }
        }
        if (requested.kind().equals("button") && node instanceof ButtonBase button
                && label(button.getText()).equals(requested.name())) return button::fire;
        if (requested.kind().equals("tab") && node instanceof TabPane pane) {
            for (Tab tab : pane.getTabs()) {
                if (tab.getText().equals(requested.name()) && !tab.isDisable()) {
                    return () -> {
                        if (pane.getSelectionModel().getSelectedItem() == tab) {
                            var other = pane.getTabs().stream().filter(t -> t != tab && !t.isDisable())
                                    .findFirst().orElseThrow();
                            pane.getSelectionModel().select(other);
                            if (pane.getSelectionModel().getSelectedItem() != other)
                                throw new AssertionError("Could not switch away from " + tab.getText());
                        }
                        pane.getSelectionModel().select(tab);
                        if (pane.getSelectionModel().getSelectedItem() != tab)
                            throw new AssertionError("Tab did not select: " + tab.getText());
                        complete = true;
                    };
                }
            }
        }
        if (node instanceof Parent parent) {
            for (Node child : parent.getChildrenUnmodifiable()) {
                Runnable match = find(child, requested);
                if (match != null) return match;
            }
        }
        return null;
    }

    private static void capture(String output) {
        Path target = Path.of(output);
        if (Files.exists(target)) return;
        var windows = Window.getWindows().stream().filter(Window::isShowing)
                .filter(Stage.class::isInstance).map(Stage.class::cast)
                .filter(stage -> stage.getScene() != null && stage.getTitle() != null
                        && !stage.getTitle().matches("(?i).*(exception|failed|error).*")).toList();
        if (windows.isEmpty()) return;
        var lines = new ArrayList<String>();
        for (Stage stage : windows) {
            stage.getScene().getRoot().applyCss();
            stage.getScene().getRoot().layout();
            lines.add("WINDOW " + stage.getTitle());
            visit(stage.getScene().getRoot(), lines);
        }
        if (lines.size() < 3) return;
        String app = System.getProperty("be.test.app");
        if (app != null) {
            boolean form = Boolean.getBoolean("be.test.form");
            if (action == null) {
                Action requested = form && app.equals("BEDatabaseDesigner")
                        ? new Action("button", "Add Table") : ACTIONS.get(app);
                if (requested == null) throw new IllegalArgumentException(app);
                for (Stage stage : windows) {
                    Runnable operation = find(stage.getScene().getRoot(), requested);
                    if (operation == null) continue;
                    action = requested;
                    before = lines;
                    started = System.nanoTime();
                    Platform.runLater(operation);
                    return;
                }
                return;
            }
            if (form) {
                if (!finishForm(app, windows)) return;
                lines.addFirst("UI FORM PASS " + app + ": " + (app.equals("BECatalog")
                        ? "created item and verified it in the catalog table"
                        : app.equals("BEClassCommandDesigner") ? "renamed a command class and verified its window title"
                        : "created a table and verified the SQL preview"));
            } else if (!complete && !lines.equals(before)
                    && System.nanoTime() - started > 800_000_000L) {
                if (action.kind().equals("menu") || action.name().equals("Preflight")
                        || action.name().equals("Daily to-do window") || action.name().equals("Class and Method")) {
                    complete = windows.size() > before.stream().filter(l -> l.startsWith("WINDOW ")).count();
                } else {
                    String expected = action.name().equals("General Journal") ? "TAB General Journal" : "BUTTON Add";
                    complete = lines.stream().anyMatch(l -> l.startsWith(expected) && !before.contains(l));
                }
            }
            if (!form) {
                if (!complete) return;
                lines.addFirst("UI ACTION PASS " + app + ": " + action.name());
            }
        }
        try {
            Files.writeString(target, String.join("\n", lines) + "\n");
        } catch (Exception failure) {
            failure.printStackTrace();
        }
    }

    private static void visit(Node node, List<String> lines) {
        if (lines.size() >= 200 || !node.isVisible()) return;
        if (node instanceof MenuBar bar) {
            for (Menu menu : bar.getMenus()) addMenu(menu, "", lines);
        } else if (node instanceof TabPane pane) {
            for (Tab tab : pane.getTabs()) lines.add("TAB " + tab.getText());
        } else if (node instanceof ButtonBase button) {
            lines.add("BUTTON " + button.getText() + " [" + button.getId() + "]");
        } else if (node instanceof TextInputControl input) {
            lines.add("INPUT " + input.getPromptText() + " [" + input.getId() + "]");
        } else if (node instanceof TableView<?> table) {
            lines.add("TABLE " + table.getColumns().stream().map(TableColumn::getText).toList());
        } else if (node.getClass().getSimpleName().equals("WebView")) {
            lines.add("WEBVIEW");
        }
        if (node instanceof Parent parent)
            for (Node child : parent.getChildrenUnmodifiable()) visit(child, lines);
    }

    private static void addMenu(MenuItem item, String prefix, List<String> lines) {
        if (lines.size() >= 200 || !item.isVisible() || item instanceof SeparatorMenuItem) return;
        String label = prefix + item.getText();
        lines.add("MENU " + label);
        if (item instanceof Menu menu)
            for (MenuItem child : menu.getItems()) addMenu(child, label + " > ", lines);
    }
}
