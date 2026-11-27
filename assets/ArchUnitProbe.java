import com.tngtech.archunit.ArchConfiguration;
import com.tngtech.archunit.core.domain.JavaClass;
import com.tngtech.archunit.core.domain.JavaClasses;
import com.tngtech.archunit.core.domain.Source;
import com.tngtech.archunit.core.importer.ClassFileImporter;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Base64;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.stream.Collectors;

class ArchUnitProbe {
    public static void main(String[] args) throws Exception {
        var roots = Files.readAllLines(Path.of(args[0])).stream()
                .map(value -> new String(Base64.getDecoder().decode(value), StandardCharsets.UTF_8))
                .map(Path::of)
                .toList();
        ArchConfiguration.get().setResolveMissingDependenciesFromClassPath(false);
        JavaClasses classes = new ClassFileImporter().importPaths(roots);
        var names = new TreeSet<String>();
        for (JavaClass type : classes) {
            names.add(type.getName());
        }
        var rows = new TreeSet<String>();
        for (JavaClass type : classes) {
            String name = type.getName();
            String source = type.getSource().flatMap(Source::getFileName).orElse("");
            rows.add(row("type", name, source));
            var targets = new TreeMap<String, Integer>();
            for (var dependency : type.getDirectDependenciesFromSelf()) {
                String target = dependency.getTargetClass().getName();
                if (names.contains(target) && !name.equals(target)) {
                    int line = dependency.getSourceCodeLocation().getLineNumber();
                    targets.merge(target, line, (first, second) -> {
                        if (first <= 0) return second;
                        if (second <= 0) return first;
                        return Math.min(first, second);
                    });
                }
            }
            targets.forEach((target, line) -> rows.add(row("edge", name, target, line.toString())));
            for (var access : type.getFieldAccessesFromSelf()) {
                String target = access.getTargetOwner().getName();
                if (names.contains(target) && !name.equals(target)) {
                    rows.add(row("field", name, target, access.getTarget().getName(),
                            access.getAccessType().name(), Integer.toString(access.getLineNumber())));
                }
            }
        }
        Files.write(Path.of(args[1]), rows, StandardCharsets.UTF_8);
    }

    private static String row(String type, String... values) {
        return type + "\t" + Arrays.stream(values)
                .map(value -> Base64.getEncoder().encodeToString(value.getBytes(StandardCharsets.UTF_8)))
                .collect(Collectors.joining("\t"));
    }
}
