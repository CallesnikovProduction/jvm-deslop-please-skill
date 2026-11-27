package example;

import com.tngtech.archunit.core.importer.ClassFileImporter;
import org.junit.jupiter.api.Test;

import java.nio.file.Path;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

class DependencyDirectionTest {
    @Test
    void domainOwnsItsPricingPolicy() {
        var productionClasses = new ClassFileImporter().importPath(Path.of("target", "classes"));
        noClasses()
                .that().resideInAPackage("example.domain..")
                .should().dependOnClassesThat().resideInAPackage("example.infrastructure..")
                .check(productionClasses);
    }
}
