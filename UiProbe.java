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
