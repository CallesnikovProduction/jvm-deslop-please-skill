import com.lemonappdev.konsist.api.Konsist;
import com.lemonappdev.konsist.api.declaration.KoBaseDeclaration;
import com.lemonappdev.konsist.api.declaration.KoClassDeclaration;
import com.lemonappdev.konsist.api.declaration.KoFunctionDeclaration;
import com.lemonappdev.konsist.api.declaration.KoInterfaceDeclaration;
import com.lemonappdev.konsist.api.declaration.KoObjectDeclaration;
import com.lemonappdev.konsist.api.declaration.KoPropertyDeclaration;
import com.lemonappdev.konsist.api.declaration.KoTypeAliasDeclaration;
import com.lemonappdev.konsist.api.provider.KoLocationProvider;
import com.lemonappdev.konsist.api.provider.KoNameProvider;
import com.lemonappdev.konsist.api.provider.modifier.KoVisibilityModifierProvider;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Base64;
import java.util.TreeSet;
import java.util.regex.Pattern;
import java.util.stream.Collectors;

class KonsistProbe {
    private static final Pattern LINE_AND_COLUMN = Pattern.compile(":(\\d+):\\d+$");

    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]).toAbsolutePath().normalize();
        var scope = Konsist.INSTANCE.scopeFromExternalDirectory(root.toString());
        var rows = new TreeSet<String>();
        for (var file : scope.getFiles()) {
            Path path = Path.of(file.getPath()).toAbsolutePath().normalize();
            if (!path.startsWith(root)) {
                throw new IllegalStateException("Konsist returned an out-of-scope file");
            }
            String relative = root.relativize(path).toString().replace(File.separatorChar, '/');
            var pkg = file.getPackagee();
            rows.add(row("package", relative, pkg == null ? "" : pkg.getName()));
            for (var imported : file.getImports()) {
                if (!imported.getName().equals("null")) {
                    String target = imported.getName() + (imported.isWildcard() ? ".*" : "");
                    rows.add(row("import", relative, target, line(imported)));
                }
            }
            for (var declaration : file.declarations(false, false)) {
                String kind = kind(declaration);
                if (kind != null && declaration instanceof KoNameProvider named) {
                    rows.add(row("declaration", relative, named.getName(), kind,
                            visibility(declaration), line(declaration)));
                }
            }
        }
        Files.write(Path.of(args[1]), rows, StandardCharsets.UTF_8);
    }

    private static String kind(KoBaseDeclaration declaration) {
        if (declaration instanceof KoClassDeclaration) return "class";
        if (declaration instanceof KoInterfaceDeclaration) return "interface";
        if (declaration instanceof KoObjectDeclaration) return "object";
        if (declaration instanceof KoTypeAliasDeclaration) return "typealias";
        if (declaration instanceof KoPropertyDeclaration) return "property";
        if (declaration instanceof KoFunctionDeclaration) return "function";
        return null;
    }

    private static String visibility(KoBaseDeclaration declaration) {
        if (!(declaration instanceof KoVisibilityModifierProvider modifier)) return "unknown";
        if (modifier.getHasPrivateModifier()) return "private";
        if (modifier.getHasInternalModifier()) return "internal";
        if (modifier.getHasProtectedModifier()) return "protected";
        if (modifier.getHasPublicOrDefaultModifier()) return "public";
        return "unknown";
    }

    private static String line(KoBaseDeclaration declaration) {
        if (declaration instanceof KoLocationProvider location) {
            var matcher = LINE_AND_COLUMN.matcher(location.getLocation());
            if (matcher.find()) return matcher.group(1);
        }
        return "0";
    }

    private static String row(String type, String... values) {
        return type + "\t" + Arrays.stream(values)
                .map(value -> Base64.getEncoder().encodeToString(value.getBytes(StandardCharsets.UTF_8)))
                .collect(Collectors.joining("\t"));
    }
}
