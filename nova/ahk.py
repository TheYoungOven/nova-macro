"""A small interpreter for the subset of AutoHotkey v2 used by Natro Macro's path and pattern files.

It understands: assignments, command-style and function-style calls, Send key strings,
if/else, loop, while, switch/case, blocks, implicit string concatenation, and the usual
operators. Movement builtins (Walk, nm_Walk, HyperSleep, ...) are supplied by the host."""
import math
import re

KEYWORDS = {"if", "else", "loop", "while", "switch", "case", "default", "return", "break", "continue",
            "for", "in", "and", "or", "not"}
COMMANDS = {"send", "sendinput", "sendevent", "sleep", "setkeydelay", "click", "mousemove", "keywait"}


class AhkError(Exception):
    pass


class Tok:
    __slots__ = ("kind", "val", "space", "line")

    def __init__(self, kind, val, space, line):
        self.kind, self.val, self.space, self.line = kind, val, space, line

    def __repr__(self):
        return f"{self.kind}:{self.val!r}"


OPS = sorted([":=", "+=", "-=", "*=", "/=", ".=", "==", "!=", "<>", "<=", ">=", "&&", "||", "**", "//",
              "++", "--", "?", ":", ",", "(", ")", "[", "]", "{", "}", "+", "-", "*", "/", "<", ">", "=",
              "!", ".", "~", "&", "|", "^"], key=len, reverse=True)


def tokenize(src):
    toks, i, n, line = [], 0, len(src), 1
    src = src.lstrip("﻿")
    space = True
    at_line_start = True
    while i < n:
        c = src[i]
        if c == "\n":
            toks.append(Tok("NL", "\n", space, line)); line += 1; i += 1; space = True; at_line_start = True
            continue
        if c in " \t\r":
            i += 1; space = True
            continue
        if c == ";" and (space or at_line_start):
            while i < n and src[i] != "\n":
                i += 1
            continue
        if at_line_start and src.startswith("/*", i):
            j = src.find("*/", i)
            j = n if j < 0 else j + 2
            line += src.count("\n", i, j); i = j
            continue
        at_line_start = False
        if c in "\"'":
            q, j, out = c, i + 1, []
            while j < n and src[j] != q:
                if src[j] == "`" and j + 1 < n:
                    out.append({"n": "\n", "t": "\t", "r": "\r"}.get(src[j + 1], src[j + 1])); j += 2
                else:
                    out.append(src[j]); j += 1
            toks.append(Tok("STR", "".join(out), space, line)); i = j + 1; space = False
            continue
        m = re.match(r"0x[0-9a-fA-F]+|\d+\.\d*|\.\d+|\d+", src[i:])
        if m and not (c == "." and toks and toks[-1].kind in ("ID", "NUM", "STR") and not space):
            t = m.group(0)
            toks.append(Tok("NUM", int(t, 16) if t.startswith("0x") else (float(t) if "." in t else int(t)), space, line))
            i += len(t); space = False
            continue
        m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", src[i:])
        if m:
            toks.append(Tok("ID", m.group(0), space, line)); i += len(m.group(0)); space = False
            continue
        for op in OPS:
            if src.startswith(op, i):
                toks.append(Tok("OP", op, space, line)); i += len(op); space = False
                break
        else:
            raise AhkError(f"line {line}: unexpected character {c!r}")
    toks.append(Tok("NL", "\n", True, line))
    toks.append(Tok("EOF", None, True, line))
    return toks


# ---------------------------------------------------------------- parser -> nested tuples
class Parser:
    def __init__(self, src):
        self.t = tokenize(src)
        self.p = 0
        self.funcs = {}

    def peek(self, k=0):
        return self.t[self.p + k]

    def next(self):
        tok = self.t[self.p]; self.p += 1
        return tok

    def is_op(self, v, k=0):
        tok = self.peek(k)
        return tok.kind == "OP" and tok.val == v

    def is_kw(self, v, k=0):
        tok = self.peek(k)
        return tok.kind == "ID" and tok.val.lower() == v

    def expect_op(self, v):
        tok = self.next()
        if tok.kind != "OP" or tok.val != v:
            raise AhkError(f"line {tok.line}: expected {v!r}, got {tok.val!r}")
        return tok

    def skip_nl(self):
        while self.peek().kind == "NL":
            self.p += 1

    def program(self):
        stmts = []
        self.skip_nl()
        while self.peek().kind != "EOF":
            stmts.append(self.statement())
            self.skip_nl()
        return ("block", stmts)

    def block_or_stmt(self):
        self.skip_nl()
        if self.is_op("{"):
            return self.block()
        return self.statement()

    def block(self):
        self.expect_op("{")
        stmts = []
        self.skip_nl()
        while not self.is_op("}"):
            if self.peek().kind == "EOF":
                raise AhkError("missing }")
            stmts.append(self.statement())
            self.skip_nl()
        self.expect_op("}")
        return ("block", stmts)

    def statement(self):
        tok = self.peek()
        if tok.kind == "OP" and tok.val == "{":
            return self.block()
        if tok.kind == "ID":
            kw = tok.val.lower()
            if self.is_op("(", 1) and not self.peek(1).space and self.is_funcdef():
                return self.funcdef()
            if kw == "if":
                self.next()
                cond = self.expr()
                body = self.block_or_stmt()
                save = self.p
                self.skip_nl()
                if self.is_kw("else"):
                    self.next()
                    return ("if", cond, body, self.block_or_stmt())
                self.p = save
                return ("if", cond, body, None)
            if kw == "loop":
                self.next()
                count = None if (self.is_op("{") or self.peek().kind == "NL") else self.expr()
                return ("loop", count, self.block_or_stmt())
            if kw == "while":
                self.next()
                cond = self.expr()
                return ("while", cond, self.block_or_stmt())
            if kw == "for":
                self.next()
                names = [self.next().val]
                while self.is_op(","):
                    self.next(); names.append(self.next().val)
                if not self.is_kw("in"):
                    raise AhkError(f"line {tok.line}: expected 'in'")
                self.next()
                return ("for", names, self.expr(), self.block_or_stmt())
            if kw == "switch":
                return self.switch()
            if kw in ("break", "continue", "return"):
                self.next()
                val = None
                if kw == "return" and self.peek().kind not in ("NL", "EOF") and not self.is_op("}"):
                    val = self.expr()
                return (kw, val)
            if kw in COMMANDS and not (self.is_op("(", 1) and not self.peek(1).space):
                self.next()
                args = []
                if self.peek().kind not in ("NL", "EOF") and not self.is_op("}"):
                    if self.is_op(","):
                        args.append(("str", ""))
                    else:
                        args.append(self.expr())
                    while self.is_op(","):
                        self.next(); args.append(self.expr())
                return ("call", tok.val, args)
        exprs = [self.expr()]
        while self.is_op(","):
            self.next(); exprs.append(self.expr())
        return ("exprs", exprs)

    def is_funcdef(self):
        depth, k = 0, 1
        while True:
            tok = self.peek(k)
            if tok.kind == "EOF":
                return False
            if tok.kind == "OP" and tok.val == "(":
                depth += 1
            elif tok.kind == "OP" and tok.val == ")":
                depth -= 1
                if depth == 0:
                    j = k + 1
                    while self.peek(j).kind == "NL":
                        j += 1
                    return self.peek(j).kind == "OP" and self.peek(j).val == "{"
            elif tok.kind == "NL" and depth == 0:
                return False
            k += 1

    def funcdef(self):
        name = self.next().val
        self.expect_op("(")
        params = []
        while not self.is_op(")"):
            if self.is_op("&"):
                self.next()
            pname = self.next().val
            variadic, default = False, None
            if self.is_op("*"):
                self.next(); variadic = True
            if self.is_op(":="):
                self.next(); default = self.ternary()
            params.append((pname, variadic, default))
            if self.is_op(","):
                self.next()
        self.expect_op(")")
        self.skip_nl()
        body = self.block()
        self.funcs[name.lower()] = (params, body)
        return ("block", [])

    def switch(self):
        self.next()
        subject = None if self.is_op("{") else self.expr()
        if self.is_op(","):
            self.next(); self.expr()   # case-sense flag, ignored
        self.skip_nl()
        self.expect_op("{")
        cases, default = [], None
        self.skip_nl()
        while not self.is_op("}"):
            if self.is_kw("case"):
                self.next()
                vals = [self.expr()]
                while self.is_op(","):
                    self.next(); vals.append(self.expr())
                self.expect_op(":")
                cases.append((vals, self.case_body()))
            elif self.is_kw("default"):
                self.next(); self.expect_op(":")
                default = self.case_body()
            else:
                raise AhkError(f"line {self.peek().line}: expected case/default in switch")
            self.skip_nl()
        self.expect_op("}")
        return ("switch", subject, cases, default)

    def case_body(self):
        stmts = []
        self.skip_nl()
        while not (self.is_kw("case") or self.is_kw("default") or self.is_op("}")):
            stmts.append(self.statement())
            self.skip_nl()
        return ("block", stmts)

    # --- expressions (precedence climbing)
    def expr(self):
        return self.assign()

    def assign(self):
        left = self.ternary()
        if self.peek().kind == "OP" and self.peek().val in (":=", "+=", "-=", "*=", "/=", ".="):
            op = self.next().val
            right = self.assign()
            if left[0] != "var":
                raise AhkError("can only assign to a variable")
            return ("assign", left[1], op, right)
        return left

    def ternary(self):
        cond = self.logic_or()
        if self.is_op("?"):
            self.next()
            a = self.assign()
            self.expect_op(":")
            b = self.assign()
            return ("tern", cond, a, b)
        return cond

    def logic_or(self):
        left = self.logic_and()
        while self.is_op("||") or self.is_kw("or"):
            self.next(); left = ("or", left, self.logic_and())
        return left

    def logic_and(self):
        left = self.logic_not()
        while self.is_op("&&") or self.is_kw("and"):
            self.next(); left = ("and", left, self.logic_not())
        return left

    def logic_not(self):
        if self.is_kw("not"):
            self.next(); return ("not", self.logic_not())
        return self.compare()

    def compare(self):
        left = self.concat()
        while self.peek().kind == "OP" and self.peek().val in ("=", "==", "!=", "<>", "<", ">", "<=", ">="):
            op = self.next().val
            left = ("cmp", op, left, self.concat())
        return left

    def starts_operand(self, tok):
        if tok.kind in ("NUM", "STR"):
            return True
        if tok.kind == "ID":
            return tok.val.lower() not in KEYWORDS
        return tok.kind == "OP" and tok.val in ("(", "[", "!")

    def concat(self):
        left = self.bitwise()
        while True:
            tok = self.peek()
            if tok.kind == "OP" and tok.val == "." and tok.space:
                self.next(); left = ("cat", left, self.bitwise())
            elif tok.space and self.starts_operand(tok):
                left = ("cat", left, self.bitwise())
            else:
                return left

    def bitwise(self):
        left = self.additive()
        while self.peek().kind == "OP" and self.peek().val in ("&", "|", "^"):
            op = self.next().val
            left = ("bin", op, left, self.additive())
        return left

    def additive(self):
        left = self.term()
        while self.peek().kind == "OP" and self.peek().val in ("+", "-"):
            op = self.next().val
            left = ("bin", op, left, self.term())
        return left

    def term(self):
        left = self.unary()
        while self.peek().kind == "OP" and self.peek().val in ("*", "/", "//"):
            if self.peek().val == "*" and (self.is_op(")", 1) or self.is_op(",", 1) or self.is_op("]", 1)):
                break   # `args*` spread, not multiplication
            op = self.next().val
            left = ("bin", op, left, self.unary())
        return left

    def unary(self):
        if self.is_op("-"):
            self.next(); return ("neg", self.unary())
        if self.is_op("+"):
            self.next(); return self.unary()
        if self.is_op("!"):
            self.next(); return ("not", self.unary())
        if self.is_op("&"):
            self.next(); return self.unary()
        return self.power()

    def power(self):
        base = self.postfix()
        if self.is_op("**"):
            self.next()
            return ("bin", "**", base, self.unary())
        return base

    def postfix(self):
        node = self.primary()
        while True:
            tok = self.peek()
            if tok.kind == "OP" and tok.val == "(" and not tok.space and node[0] == "var":
                self.next()
                args = self.args(")")
                node = ("callx", node[1], args)
            elif tok.kind == "OP" and tok.val == "[" and not tok.space:
                self.next()
                idx = self.expr(); self.expect_op("]")
                node = ("index", node, idx)
            elif tok.kind == "OP" and tok.val in ("++", "--") and node[0] == "var":
                self.next()
                node = ("assign", node[1], "+=" if tok.val == "++" else "-=", ("num", 1))
            else:
                return node

    def args(self, close):
        args = []
        self.skip_nl()
        if self.is_op(close):
            self.next(); return args
        while True:
            self.skip_nl()
            a = self.expr()
            if self.is_op("*") and (self.is_op(close, 1) or self.is_op(",", 1)):
                self.next(); a = ("spread", a)
            args.append(a)
            self.skip_nl()
            if self.is_op(","):
                self.next(); continue
            self.expect_op(close)
            return args

    def primary(self):
        tok = self.next()
        if tok.kind == "NUM":
            return ("num", tok.val)
        if tok.kind == "STR":
            return ("str", tok.val)
        if tok.kind == "ID":
            return ("var", tok.val)
        if tok.kind == "OP" and tok.val == "(":
            self.skip_nl()
            inner = self.expr()
            while self.is_op(","):          # (a, b) evaluates both, value of last
                self.next(); inner = ("seq", inner, self.expr())
            self.skip_nl()
            self.expect_op(")")
            return inner
        if tok.kind == "OP" and tok.val == "[":
            return ("list", self.args("]"))
        raise AhkError(f"line {tok.line}: unexpected {tok.val!r}")


# ---------------------------------------------------------------- evaluator
class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class _Return(Exception):
    pass


def to_num(v):
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, str):
        s = v.strip()
        try:
            return int(s, 16) if s.lower().startswith("0x") else (float(s) if "." in s else int(s))
        except ValueError:
            return None
    return None


def to_str(v):
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float):
        if v.is_integer() and abs(v) < 1e15:
            return f"{v:.6f}"
        return f"{v:.6f}".rstrip("0") if abs(v) < 1e15 else repr(v)
    if v is None:
        return ""
    return str(v)


def truthy(v):
    if isinstance(v, str):
        return v != "" and v != "0"
    return bool(v)


class Interpreter:
    """Runs an AHK subset program. `host` supplies variables (dict) and builtins (dict name->callable)."""

    def __init__(self, variables, builtins, check=None):
        self.vars = {k.lower(): v for k, v in variables.items()}
        self.builtins = {k.lower(): v for k, v in builtins.items()}
        self.check = check or (lambda: None)
        self.loop_index = []

    def run(self, src):
        parser = Parser(src)
        tree = parser.program()
        self.funcs = getattr(self, "funcs", {})
        self.funcs.update(parser.funcs)
        try:
            self.exec(tree)
        except _Return:
            pass

    def exec(self, node):
        self.check()
        kind = node[0]
        if kind == "block":
            for s in node[1]:
                self.exec(s)
        elif kind == "exprs":
            for e in node[1]:
                self.eval(e)
        elif kind == "call":
            self.call(node[1], self.eval_args(node[2]))
        elif kind == "if":
            if truthy(self.eval(node[1])):
                self.exec(node[2])
            elif node[3] is not None:
                self.exec(node[3])
        elif kind == "loop":
            count = None if node[1] is None else to_num(self.eval(node[1]))
            i = 0
            while count is None or i < count:
                i += 1
                self.loop_index.append(i)
                try:
                    self.exec(node[2])
                except _Break:
                    break
                except _Continue:
                    pass
                finally:
                    self.loop_index.pop()
                if count is None and i > 100000:
                    break
        elif kind == "while":
            i = 0
            while truthy(self.eval(node[1])):
                i += 1
                self.loop_index.append(i)
                try:
                    self.exec(node[2])
                except _Break:
                    break
                except _Continue:
                    pass
                finally:
                    self.loop_index.pop()
        elif kind == "for":
            seq = self.eval(node[2])
            items = list(enumerate(seq, 1)) if isinstance(seq, list) else list(seq.items()) if isinstance(seq, dict) else []
            for k, v in items:
                if len(node[1]) == 1:
                    self.vars[node[1][0].lower()] = v if isinstance(seq, list) else k
                else:
                    self.vars[node[1][0].lower()], self.vars[node[1][1].lower()] = k, v
                try:
                    self.exec(node[3])
                except _Break:
                    break
                except _Continue:
                    pass
        elif kind == "switch":
            subj = True if node[1] is None else self.eval(node[1])
            for vals, body in node[2]:
                if any(self.equal(subj, self.eval(v)) for v in vals):
                    self.exec(body)
                    break
            else:
                if node[3] is not None:
                    self.exec(node[3])
        elif kind == "break":
            raise _Break()
        elif kind == "continue":
            raise _Continue()
        elif kind == "return":
            raise _Return()
        else:
            raise AhkError(f"unknown statement {kind}")

    def equal(self, a, b, case=False):
        na, nb = to_num(a), to_num(b)
        if na is not None and nb is not None:
            return na == nb
        sa, sb = to_str(a), to_str(b)
        return sa == sb if case else sa.lower() == sb.lower()

    def getvar(self, name):
        low = name.lower()
        if low == "a_index":
            return self.loop_index[-1] if self.loop_index else 0
        if low == "true":
            return 1
        if low == "false":
            return 0
        return self.vars.get(low, "")

    def eval_args(self, nodes):
        out = []
        for a in nodes:
            if a[0] == "spread":
                v = self.eval(a[1])
                out.extend(v if isinstance(v, list) else [v])
            else:
                out.append(self.eval(a))
        return out

    def call(self, name, args):
        user = getattr(self, "funcs", {}).get(name.lower())
        if user is not None:
            params, body = user
            saved = dict(self.vars)
            for i, (pname, variadic, default) in enumerate(params):
                if variadic:
                    self.vars[pname.lower()] = list(args[i:])
                else:
                    self.vars[pname.lower()] = args[i] if i < len(args) else (self.eval(default) if default else "")
            try:
                self.exec(body)
            except _Return:
                pass
            finally:
                self.vars = saved
            return ""
        fn = self.builtins.get(name.lower())
        if fn is None:
            raise AhkError(f"unknown function {name}()")
        return fn(*args)

    def eval(self, node):
        kind = node[0]
        if kind == "num" or kind == "str":
            return node[1]
        if kind == "var":
            return self.getvar(node[1])
        if kind == "list":
            return [self.eval(a) for a in node[1]]
        if kind == "callx":
            return self.call(node[1], self.eval_args(node[2]))
        if kind == "cat":
            return to_str(self.eval(node[1])) + to_str(self.eval(node[2]))
        if kind == "seq":
            self.eval(node[1]); return self.eval(node[2])
        if kind == "neg":
            return -(to_num(self.eval(node[1])) or 0)
        if kind == "not":
            return 0 if truthy(self.eval(node[1])) else 1
        if kind == "and":
            return 1 if truthy(self.eval(node[1])) and truthy(self.eval(node[2])) else 0
        if kind == "or":
            a = self.eval(node[1])
            return a if truthy(a) else self.eval(node[2])
        if kind == "tern":
            return self.eval(node[2]) if truthy(self.eval(node[1])) else self.eval(node[3])
        if kind == "index":
            seq, idx = self.eval(node[1]), self.eval(node[2])
            if isinstance(seq, list):
                return seq[int(to_num(idx)) - 1]
            if isinstance(seq, dict):
                return seq.get(idx, "")
            return ""
        if kind == "cmp":
            op, a, b = node[1], self.eval(node[2]), self.eval(node[3])
            if op in ("=", "=="):
                return 1 if self.equal(a, b, case=(op == "==")) else 0
            if op in ("!=", "<>"):
                return 0 if self.equal(a, b) else 1
            na, nb = to_num(a), to_num(b)
            if na is None or nb is None:
                na, nb = to_str(a).lower(), to_str(b).lower()
            return 1 if {"<": na < nb, ">": na > nb, "<=": na <= nb, ">=": na >= nb}[op] else 0
        if kind == "bin":
            op = node[1]
            a, b = to_num(self.eval(node[2])) or 0, to_num(self.eval(node[3])) or 0
            if op == "+": return a + b
            if op == "-": return a - b
            if op == "*": return a * b
            if op == "/": return a / b if b else 0
            if op == "//": return int(a // b) if b else 0
            if op == "**": return a ** b
            if op == "&": return int(a) & int(b)
            if op == "|": return int(a) | int(b)
            if op == "^": return int(a) ^ int(b)
        if kind == "assign":
            name, op, rhs = node[1].lower(), node[2], self.eval(node[3])
            cur = self.vars.get(name, "")
            if op == ":=":
                val = rhs
            elif op == ".=":
                val = to_str(cur) + to_str(rhs)
            else:
                a, b = to_num(cur) or 0, to_num(rhs) or 0
                val = {"+=": a + b, "-=": a - b, "*=": a * b, "/=": a / b if b else 0}[op]
            self.vars[name] = val
            return val
        raise AhkError(f"unknown expression {kind}")


# ---------------------------------------------------------------- Send "{key down}..." parsing
SEND_RE = re.compile(r"\{([^{}\s]+|\{|\})(?:\s+(down|up|\d+))?\}|(.)", re.S)


def parse_send(text, resolve=lambda k: k):
    """Turn an AHK Send string into [(key, action)] with action 'down', 'up' or a repeat count."""
    out = []
    for m in SEND_RE.finditer(text):
        if m.group(1):
            key, act = resolve(m.group(1)), (m.group(2) or "1").lower()
            out.append((key, act if act in ("down", "up") else int(act)))
        elif m.group(3) and not m.group(3).isspace():
            out.append((resolve(m.group(3)), 1))
        elif m.group(3) == " ":
            out.append(("space", 1))
    return out


MATH = {
    "sqrt": math.sqrt, "abs": abs, "round": lambda x, n=0: round(float(to_num(x) or 0), int(to_num(n) or 0)) if n else int(round(float(to_num(x) or 0))),
    "floor": lambda x: math.floor(to_num(x) or 0), "ceil": lambda x: math.ceil(to_num(x) or 0),
    "max": lambda *a: max(to_num(x) or 0 for x in a), "min": lambda *a: min(to_num(x) or 0 for x in a),
    "mod": lambda a, b: math.fmod(to_num(a) or 0, to_num(b) or 1), "integer": lambda x: int(to_num(x) or 0),
    "float": lambda x: float(to_num(x) or 0), "instr": lambda h, n, *a: (to_str(h).lower().find(to_str(n).lower()) + 1),
    "strlen": lambda s: len(to_str(s)), "substr": lambda s, p, n=None: to_str(s)[int(p) - 1:(int(p) - 1 + int(n)) if n is not None else None],
    "type": lambda v: "Array" if isinstance(v, list) else "String" if isinstance(v, str) else "Integer" if isinstance(v, int) else "Float",
}
