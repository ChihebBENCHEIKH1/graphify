"""Regression tests, one per defect found by adversarial verification.

Every case here is a bug that shipped and was caught by an agent reading real source.
They are written against synthetic fixtures rather than the workspace so they stay
valid when the code changes, and so a failure names the parsing rule that broke.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from graphify.parsers.kotlin import parse_kotlin          # noqa: E402
from graphify.parsers.koin import extract_bindings        # noqa: E402


def kt(src: str):
    return parse_kotlin("fixture.kt", src.encode())


# --------------------------------------------------------------------- guards
def test_elvis_guard_renders_as_null_check():
    f = kt('''
class A(private val repo: R) {
    fun invoke(id: Long): Boolean {
        val x = repo.get(id) ?: return false
        return true
    }
}''')
    g = f.decls[0].functions[0].guards
    assert any(x.kind == "elvis_return" and "repo.get(id)" in x.condition for x in g)


def test_element_scope_return_is_not_a_function_exit():
    """`return@mapNotNull` skips one item; calling that "it stopped" misleads."""
    f = kt('''
class A {
    fun invoke(xs: List<Int>) = xs.mapNotNull {
        if (it < 0) return@mapNotNull null
        it
    }
}''')
    g = [x for x in f.decls[0].functions[0].guards if x.kind == "if_return"]
    assert g and g[0].scope == "element"


def test_block_scope_return_is_not_a_function_exit():
    """`return@run` / `return@launch` exit a block, not the enclosing function."""
    f = kt('''
class A {
    fun invoke(x: Int?) {
        val y = x ?: run { return@run }
        scope.launch { if (x == null) return@launch }
    }
}''')
    scopes = {x.scope for x in f.decls[0].functions[0].guards}
    assert "function" not in scopes


def test_elvis_error_is_a_guard():
    """`?: error("…")` is 140 sites and was invisible: error() is a call, not a throw."""
    f = kt('''
class A(private val repo: R) {
    fun invoke(id: Long): String {
        val a = repo.get(id) ?: error("Account not found")
        return a
    }
}''')
    assert any(x.kind == "elvis_throw" for x in f.decls[0].functions[0].guards)


# ----------------------------------------------------------------- emissions
def test_dollar_ident_interpolation_is_not_glued_into_text():
    """A bare `$ident` is two string_content nodes; missing that poisons the index."""
    f = kt('''
class A {
    fun go(carrier: String) {
        logger.warn("carrier=$carrier done")
    }
}''')
    segs = f.emissions[0].segments
    assert not any("carrier=carrier" in s for s in segs), segs
    assert any("carrier=" in s for s in segs), segs


def test_concatenated_message_merges_contiguous_segments():
    """`"a " + "b"` renders contiguously; splitting it yields fragments that never match."""
    f = kt('''
class A {
    fun go(id: Long) {
        logger.error("order=" + "#${id} carrier=x")
    }
}''')
    assert any("carrier=x" in s for s in f.emissions[0].segments)


def test_bare_rethrow_emits_nothing():
    """57% of throws are rethrows of a caught variable — control flow, not a message."""
    f = kt('''
class A {
    fun go() {
        try { risky() } catch (e: Exception) { throw e }
    }
}''')
    assert not [e for e in f.emissions if e.kind == "throw" and e.segments]


def test_throw_message_may_be_the_second_argument():
    """17% of constructor-throws put the message at index 1 (ControllerException)."""
    f = kt('''
class A {
    fun go() {
        throw ControllerException(HttpStatusCode.NotFound, "preferences_not_found")
    }
}''')
    e = [x for x in f.emissions if x.kind == "throw"][0]
    assert e.exception == "ControllerException"
    assert any("preferences_not_found" in s for s in e.segments)


# --------------------------------------------------------------------- stubs
def test_handler_that_only_errors_is_flagged():
    """Trap #4: an unimplemented handler looks fully implemented."""
    f = kt('''
class HandleXUseCase(private val rabbitMQService: B) : TaskHandler<JobPayload.X> {
    override suspend fun invoke(payload: JobPayload.X, account: Account) {
        rabbitMQService.sendPlatformsJobsResponse(
            JobResponse.X(account.id, error = JobXError("not implemented"))
        )
    }
}''')
    assert f.decls[0].functions[0].stub == "always_errors"


def test_real_handler_is_not_flagged_as_stub():
    f = kt('''
class HandleXUseCase(private val repo: R) : TaskHandler<JobPayload.X> {
    override suspend fun invoke(payload: JobPayload.X, account: Account) {
        repo.save(payload)
        respond(JobResponse.X(account.id, response = payload))
    }
}''')
    assert not f.decls[0].functions[0].stub


# ----------------------------------------------------------------------- koin
def test_generic_single_binding_survives_the_grammar_misparse():
    """`single<Iface> { Impl() }` parses as a comparison; the shape must still resolve."""
    b = extract_bindings(b'''val m = module {
    single<FooUseCase> { FooUseCaseImpl(get(), get()) }
}''')
    assert b and b[0].interface == "FooUseCase" and b[0].impl == "FooUseCaseImpl"


# ------------------------------------------------------------------ structure
def test_supertype_call_vs_interface_is_distinguished():
    """`: Base(args)` is a class; `: Iface` is an interface — the paren decides."""
    f = kt("class A(x: Int) : Base(x), Iface { }")
    kinds = {s.name: s.is_constructor_call for s in f.decls[0].supers}
    assert kinds == {"Base": True, "Iface": False}


def test_generic_supertype_type_argument_is_captured():
    """That type argument is how a handler declares which payload it handles."""
    f = kt("class H : TaskHandler<JobPayload.PostsCreate> { }")
    assert f.decls[0].supers[0].type_args == ["JobPayload.PostsCreate"]


def test_kdoc_is_attached_to_declaration_and_field():
    f = kt('''
/**
 * Does a thing.
 */
data class A(
    /**
     * The identifier.
     */
    val id: Long,
)''')
    d = f.decls[0]
    assert d.doc == "Does a thing."
    assert d.ctor_params[0].doc == "The identifier."


def test_star_import_is_recorded_separately():
    """A wildcard import from outside the workspace makes bare names ambiguous."""
    f = kt("import org.opencv.core.*\nimport a.b.C\nclass A")
    assert f.star_imports == ["org.opencv.core"]
    assert "a.b.C" in f.imports


def test_bare_return_inside_inline_run_is_a_function_exit():
    """`run {}` is inline: a bare `return` inside it exits the enclosing function,
    which is the opposite of the labelled `return@run` case."""
    f = kt('''
class A(private val repo: R) {
    fun invoke(id: Long) {
        val h = repo.find(id)
            ?: run {
                logger.info("canceled")
                return
            }
    }
}''')
    assert any(x.kind == "elvis_block" for x in f.decls[0].functions[0].guards)


def test_throw_without_arguments_does_not_crash():
    """A messageless throw must not leave the interpolation flag unbound."""
    f = kt("class A { fun go() { throw CancellationException() } }")
    assert [e for e in f.emissions if e.kind == "throw"]
