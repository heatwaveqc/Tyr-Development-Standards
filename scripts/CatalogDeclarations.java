import com.sun.source.doctree.DocCommentTree;
import com.sun.source.tree.*;
import com.sun.source.util.*;
import javax.lang.model.element.Modifier;
import javax.tools.*;
import java.nio.file.*;
import java.util.*;
import java.util.stream.Collectors;

/** Parse Java declarations only. Never resolve, compile, load or execute product code. */
class CatalogDeclarations {
    static String quote(String s) {
        StringBuilder b = new StringBuilder("\"");
        for (int i=0; i<s.length(); i++) {
            char c=s.charAt(i);
            if (c=='"' || c=='\\') b.append('\\').append(c);
            else if (c<32 || Character.isSurrogate(c)) b.append(String.format("\\u%04x", (int)c));
            else b.append(c);
        }
        return b.append('"').toString();
    }
    static String shortText(String s) {
        s=s.replaceAll("\\s+", " ").strip();
        return s.length()>280 ? s.substring(0,277)+"..." : s;
    }
    static void emit(CompilationUnitTree unit, ClassTree type, TreePath path, String pkg,
                     String outer, boolean interfaceParent, Path root, DocTrees docs) {
        String name=type.getSimpleName().toString();
        if (name.isEmpty()) return;
        String qualified=outer.isEmpty()? name : outer+"."+name;
        Set<Modifier> flags=type.getModifiers().getFlags();
        String visibility=flags.contains(Modifier.PUBLIC) || interfaceParent ? "public"
            : flags.contains(Modifier.PROTECTED) ? "protected"
            : flags.contains(Modifier.PRIVATE) ? "private" : "package";
        DocCommentTree doc=docs.getDocCommentTree(path);
        String contract=doc==null ? "" : shortText(doc.getFirstSentence().stream()
            .map(Object::toString).collect(Collectors.joining(" ")));
        String members=type.getMembers().stream().filter(m -> m instanceof MethodTree)
            .map(m -> ((MethodTree)m).getName().toString()).distinct().sorted().limit(6)
            .collect(Collectors.joining(", "));
        long pos=docs.getSourcePositions().getStartPosition(unit,type);
        long line=pos<0 ? 1 : unit.getLineMap().getLineNumber(pos);
        Path file=root.relativize(Path.of(unit.getSourceFile().toUri()).toAbsolutePath().normalize());
        System.out.println("{\"package\":"+quote(pkg)+",\"name\":"+quote(qualified)
            +",\"kind\":"+quote(type.getKind().name().toLowerCase(Locale.ROOT))
            +",\"visibility\":"+quote(visibility)+",\"contract\":"+quote(contract)
            +",\"members\":"+quote(members)+",\"path\":"+quote(file.toString().replace('\\','/'))
            +",\"line\":"+line+"}");
        boolean isInterface=type.getKind()==Tree.Kind.INTERFACE || type.getKind()==Tree.Kind.ANNOTATION_TYPE;
        for (Tree member:type.getMembers())
            if (member instanceof ClassTree nested)
                emit(unit,nested,new TreePath(path,nested),pkg,qualified,isInterface,root,docs);
    }
    public static void main(String[] args) throws Exception {
        if(args.length!=1) throw new IllegalArgumentException("Expected production source directory");
        Path root=Path.of(args[0]).toAbsolutePath().normalize();
        List<Path> files;
        try(var stream=Files.walk(root)) {
            files=stream.filter(p -> Files.isRegularFile(p) && p.toString().endsWith(".java")).sorted().toList();
        }
        if(files.isEmpty()) return;
        JavaCompiler compiler=ToolProvider.getSystemJavaCompiler();
        if(compiler==null) throw new IllegalStateException("JDK 21 required");
        DiagnosticCollector<JavaFileObject> diagnostics=new DiagnosticCollector<>();
        try(StandardJavaFileManager manager=compiler.getStandardFileManager(diagnostics,Locale.ROOT,
                                                                            java.nio.charset.StandardCharsets.UTF_8)) {
            JavacTask task=(JavacTask)compiler.getTask(null,manager,diagnostics,
                List.of("-proc:none","--release","21"),null,manager.getJavaFileObjectsFromPaths(files));
            List<CompilationUnitTree> units=new ArrayList<>();
            task.parse().forEach(units::add);
            if(diagnostics.getDiagnostics().stream().anyMatch(d -> d.getKind()==Diagnostic.Kind.ERROR)) {
                diagnostics.getDiagnostics().forEach(d -> System.err.println(d.toString()));
                throw new IllegalArgumentException("Java syntax errors; cannot certify catalog");
            }
            DocTrees docs=DocTrees.instance(task);
            for(CompilationUnitTree unit:units) {
                String pkg=unit.getPackageName()==null ? "" : unit.getPackageName().toString();
                for(Tree decl:unit.getTypeDecls()) if(decl instanceof ClassTree type)
                    emit(unit,type,TreePath.getPath(unit,type),pkg,"",false,root,docs);
            }
        }
    }
}
