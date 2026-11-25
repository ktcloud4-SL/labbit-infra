"""Encrypted local page journal. No network, cloud clients, or plaintext export.

Live callers use Windows CurrentUser DPAPI and a protected user-only DACL.
SQLite FULL transactions bind each encrypted record and an encrypted head.
This protects process-interruption recovery, not administrator/whole-disk rollback.
"""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import sqlite3
import stat

from dr_cloudwatch_archive import digest, encode
from dr_storage_verify import require, safe_path, strict_json

MAX_RECORD = 18_000_000
MAX_DATABASE = 40_000_000
MAX_RECORDS = 100


class WindowsProtection:
    """DPAPI user scope, no machine scope or UI. Same-user/admin compromise excluded."""
    def __init__(self):
        require(os.name == 'nt', 'WINDOWS_DPAPI_REQUIRED')
        self.crypto = ctypes.WinDLL('crypt32', use_last_error=True)
        self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.advapi = ctypes.WinDLL('advapi32', use_last_error=True)
        self.kernel.LocalFree.argtypes = [ctypes.c_void_p]
        self.kernel.LocalFree.restype = ctypes.c_void_p

    def _crypt(self, raw, context, decrypt):
        class Blob(ctypes.Structure):
            _fields_ = [('size', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_ubyte))]
        source, entropy = ctypes.create_string_buffer(raw), ctypes.create_string_buffer(context)
        src = Blob(len(raw), ctypes.cast(source, ctypes.POINTER(ctypes.c_ubyte)))
        ent = Blob(len(context), ctypes.cast(entropy, ctypes.POINTER(ctypes.c_ubyte)))
        out = Blob()
        function = self.crypto.CryptUnprotectData if decrypt else self.crypto.CryptProtectData
        function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p,
                             ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
        function.restype = wintypes.BOOL
        require(bool(function(ctypes.byref(src), None, ctypes.byref(ent), None, None, 1, ctypes.byref(out))), 'DPAPI_FAILED')
        try:
            return ctypes.string_at(out.data, out.size)
        finally:
            self.kernel.LocalFree(out.data)

    def seal(self, raw, context):
        return self._crypt(raw, context, False)

    def open(self, raw, context):
        return self._crypt(raw, context, True)

    def _sid(self):
        token, needed = wintypes.HANDLE(), wintypes.DWORD()
        self.kernel.GetCurrentProcess.restype = wintypes.HANDLE
        self.advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        self.advapi.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        require(bool(self.advapi.OpenProcessToken(self.kernel.GetCurrentProcess(), 8, ctypes.byref(token))), 'ACL_FAILED')
        try:
            self.advapi.GetTokenInformation(token, 1, None, 0, ctypes.byref(needed))
            buf = ctypes.create_string_buffer(needed.value)
            require(bool(self.advapi.GetTokenInformation(token, 1, buf, needed, ctypes.byref(needed))), 'ACL_FAILED')
            sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
            text = wintypes.LPWSTR()
            self.advapi.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
            require(bool(self.advapi.ConvertSidToStringSidW(sid, ctypes.byref(text))), 'ACL_FAILED')
            try:
                return text.value
            finally:
                self.kernel.LocalFree(text)
        finally:
            self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            self.kernel.CloseHandle(token)

    def directory(self, path, *, create):
        self.kernel.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
        self.kernel.GetDriveTypeW.restype = wintypes.UINT
        require(self.kernel.GetDriveTypeW(str(Path(path).anchor)) == 3, 'LOCAL_FIXED_DISK_REQUIRED')
        self._acl(path, create=create, directory=True)

    def file(self, path, *, create):
        self._acl(path, create=create, directory=False)

    def _acl(self, path, *, create, directory):
        sid = self._sid()
        desired = ('D:P(A;OICI;FA;;;' if directory else 'D:P(A;;FA;;;') + sid + ')'
        sd, size = ctypes.c_void_p(), wintypes.DWORD()
        convert = self.advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW
        convert.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.DWORD)]
        get = self.advapi.GetFileSecurityW
        get.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        if create:
            require(bool(convert(desired, 1, ctypes.byref(sd), None)), 'ACL_FAILED')
            try:
                self.advapi.SetFileSecurityW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p]
                require(bool(self.advapi.SetFileSecurityW(str(path), 0x80000004, sd)), 'ACL_FAILED')
            finally:
                self.kernel.LocalFree(sd)
        get(str(path), 4, None, 0, ctypes.byref(size))
        buf = ctypes.create_string_buffer(size.value)
        require(bool(get(str(path), 4, buf, size, ctypes.byref(size))), 'ACL_FAILED')
        self._verify_acl(buf, sid, directory=directory)

    def _verify_acl(self, descriptor, sid, *, directory):
        # Compare actual ACL semantics: SDDL serializers may add AI/control flags
        # or abbreviate a trustee SID without changing its access permissions.
        class ACL(ctypes.Structure):
            _fields_ = [('revision', wintypes.BYTE), ('reserved', wintypes.BYTE),
                        ('size', wintypes.WORD), ('count', wintypes.WORD), ('reserved2', wintypes.WORD)]
        class ACE(ctypes.Structure):
            _fields_ = [('kind', wintypes.BYTE), ('flags', wintypes.BYTE),
                        ('size', wintypes.WORD), ('mask', wintypes.DWORD), ('sid_start', wintypes.DWORD)]
        present, defaulted, acl = wintypes.BOOL(), wintypes.BOOL(), ctypes.c_void_p()
        get_dacl = self.advapi.GetSecurityDescriptorDacl
        get_dacl.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL), ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.BOOL)]
        require(bool(get_dacl(descriptor, ctypes.byref(present), ctypes.byref(acl), ctypes.byref(defaulted)))
                and present.value and acl.value and not defaulted.value, 'PRIVATE_DACL_REQUIRED')
        header = ctypes.cast(acl, ctypes.POINTER(ACL)).contents
        require(header.count == 1 and header.revision in (2, 4) and header.size >= ctypes.sizeof(ACL), 'PRIVATE_DACL_REQUIRED')
        pointer = ctypes.c_void_p()
        self.advapi.GetAce.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
        require(bool(self.advapi.GetAce(acl, 0, ctypes.byref(pointer))), 'ACL_FAILED')
        require(pointer.value is not None and acl.value+ctypes.sizeof(ACL) <= pointer.value
                and pointer.value+ctypes.sizeof(ACE) <= acl.value+header.size, 'PRIVATE_DACL_REQUIRED')
        ace = ctypes.cast(pointer, ctypes.POINTER(ACE)).contents
        require(ace.size >= ctypes.sizeof(ACE)+4 and pointer.value+ace.size <= acl.value+header.size, 'PRIVATE_DACL_REQUIRED')
        actual_sid = pointer.value + ACE.sid_start.offset
        self.advapi.IsValidSid.argtypes = [ctypes.c_void_p]
        self.advapi.GetLengthSid.argtypes = [ctypes.c_void_p]
        require(bool(self.advapi.IsValidSid(actual_sid))
                and ACE.sid_start.offset+self.advapi.GetLengthSid(actual_sid) == ace.size, 'PRIVATE_DACL_REQUIRED')
        control, revision = wintypes.WORD(), wintypes.DWORD()
        self.advapi.GetSecurityDescriptorControl.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.WORD), ctypes.POINTER(wintypes.DWORD)]
        require(bool(self.advapi.GetSecurityDescriptorControl(descriptor, ctypes.byref(control), ctypes.byref(revision))), 'ACL_FAILED')
        protected = bool(control.value & 0x1000)
        require(ace.kind == 0 and ace.mask == 0x1F01FF
                and ((directory and protected and ace.flags == 3)
                     or (not directory and ((protected and ace.flags == 0) or ace.flags == 0x10))), 'PRIVATE_DACL_REQUIRED')
        expected = ctypes.c_void_p()
        self.advapi.ConvertStringSidToSidW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
        require(bool(self.advapi.ConvertStringSidToSidW(sid, ctypes.byref(expected))), 'ACL_FAILED')
        try:
            self.advapi.EqualSid.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            require(bool(self.advapi.EqualSid(actual_sid, expected)), 'PRIVATE_DACL_REQUIRED')
        finally:
            self.kernel.LocalFree(expected)


class Journal:
    """Single cooperating writer, OS lock auto-released on process exit.

    protection implements seal/open/directory; only WindowsProtection is used by
    the live public entry point. Test substitutes never protect actual log data.
    """
    def __init__(self, root, binding, protection, *, create=False, fault=lambda *_: None):
        self.root, self.protection, self.fault = Path(root).absolute(), protection, fault
        self.context = ('labbit.dr.archive-journal.v1:' + binding).encode('ascii')
        self.lock, self.db = None, None
        self.rows, self.last = [], '0' * 64
        try:
            if create:
                safe_path(self.root.parent)
                self.root.mkdir(mode=0o700)  # Never adopt/overwrite an existing directory.
            safe_path(self.root)
            require(self.root.is_dir(), 'DIRECTORY_REQUIRED')
            protection.directory(self.root, create=create)
            require(set(p.name for p in self.root.iterdir()) <= {'journal.sqlite', 'journal.sqlite-journal', 'writer.lock'}, 'UNEXPECTED_JOURNAL_FILE')
            for child in self.root.iterdir():
                self._file(child)
                protection.file(child, create=False)
            lock_path = self.root/'writer.lock'
            lock_existed = lock_path.exists()
            fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0), 0o600)
            self.lock = os.fdopen(fd, 'r+b', buffering=0)
            protection.file(lock_path, create=not lock_existed)
            if os.fstat(fd).st_size == 0:
                self.lock.write(b'0'); os.fsync(fd)
            self.lock.seek(0)
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise ValueError('JOURNAL_BUSY') from None
            path = self.root/'journal.sqlite'
            existed = path.exists()
            require(existed != create, 'EXISTING_JOURNAL_REQUIRED' if not create else 'NEW_JOURNAL_REQUIRED')
            if existed: self._file(path)
            self.db = sqlite3.connect(str(path), timeout=0)
            os.chmod(path, 0o600)
            protection.file(path, create=not existed)
            require(self.db.execute('PRAGMA journal_mode=DELETE').fetchone()[0] == 'delete', 'JOURNAL_MODE')
            self.db.execute('PRAGMA synchronous=FULL')
            self.db.execute('PRAGMA temp_store=MEMORY')
            self.db.execute('PRAGMA trusted_schema=OFF')
            require(self.db.execute('PRAGMA synchronous').fetchone()[0] == 2, 'JOURNAL_SYNC')
            if create:
                with self.db:
                    self.db.execute('CREATE TABLE records (seq INTEGER PRIMARY KEY, cipher BLOB NOT NULL)')
                    self.db.execute('CREATE TABLE head (id INTEGER PRIMARY KEY CHECK(id=1), cipher BLOB NOT NULL)')
                    self.db.execute('INSERT INTO head VALUES (1, ?)', (protection.seal(encode(dict(count=0, last=self.last)), self.context),))
            require(self.db.execute('PRAGMA quick_check').fetchall() == [('ok',)], 'JOURNAL_CORRUPT')
            head_rows = self.db.execute('SELECT cipher FROM head').fetchall()
            require(len(head_rows) == 1, 'JOURNAL_HEAD')
            head = self._decode(head_rows[0][0])
            rows = self.db.execute('SELECT seq, cipher FROM records ORDER BY seq LIMIT ?', (MAX_RECORDS+1,)).fetchall()
            require(len(rows) <= MAX_RECORDS and head['count'] == len(rows), 'JOURNAL_HEAD')
            for seq, cipher in rows:
                row = self._decode(cipher)
                require(seq == len(self.rows) == row['seq'] and row['previous'] == self.last, 'JOURNAL_CHAIN')
                self.rows.append(row)
                self.last = digest(cipher)
            require(head['last'] == self.last, 'JOURNAL_HEAD')
        except BaseException:
            self.close()
            raise

    def _file(self, path):
        safe_path(path)
        info = path.stat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= MAX_DATABASE, 'JOURNAL_FILE_INVALID')

    def _decode(self, cipher):
        require(isinstance(cipher, bytes) and 0 < len(cipher) <= MAX_RECORD, 'JOURNAL_RECORD_SIZE')
        return strict_json(self.protection.open(cipher, self.context))

    def append(self, kind, value):
        require(len(self.rows) < MAX_RECORDS, 'JOURNAL_RECORD_LIMIT')
        row = dict(seq=len(self.rows), previous=self.last, kind=kind, value=value)
        raw = encode(row)
        require(len(raw) <= MAX_RECORD-4096, 'JOURNAL_RECORD_SIZE')
        cipher = self.protection.seal(raw, self.context)
        require((self.root/'journal.sqlite').stat().st_size+len(cipher)+16384 <= MAX_DATABASE, 'JOURNAL_DATABASE_LIMIT')
        head = self.protection.seal(encode(dict(count=len(self.rows)+1, last=digest(cipher))), self.context)
        try:
            self.db.execute('BEGIN IMMEDIATE')
            self.db.execute('INSERT INTO records VALUES (?, ?)', (len(self.rows), cipher))
            self.db.execute('UPDATE head SET cipher=? WHERE id=1', (head,))
            self.fault('before_commit', kind)
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
        self.rows.append(row); self.last = digest(cipher)
        self.fault('after_commit', kind)
        return row

    def close(self):
        try:
            if self.db is not None:
                db, self.db = self.db, None
                db.close()
        finally:
            if self.lock is not None:
                lock, self.lock = self.lock, None
                lock.close()

    def __enter__(self): return self
    def __exit__(self, *_): self.close()
