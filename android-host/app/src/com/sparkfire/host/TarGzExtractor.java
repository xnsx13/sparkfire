package com.sparkfire.host;

import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.util.Log;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

/**
 * 纯 Java 的 tar.gz 解压器（GNU tar 格式 + PAX 扩展），
 * 支持普通文件、目录、符号链接、硬链接，保留可执行权限。
 * Android 没有系统 tar 命令可用（旧版 ROM），所以自带实现。
 */
public class TarGzExtractor {

    private static final String TAG = "SparkFireTar";

    public interface Progress {
        void onProgress(int pct, String currentPath);
    }

    public static void extract(InputStream raw, long totalCompressed, File dest, Progress p)
            throws IOException {
        long total = totalCompressed;
        CountingInputStream cis = new CountingInputStream(
                new BufferedInputStream(raw, 1 << 16));
        GZIPInputStream gz = new GZIPInputStream(cis, 1 << 16);

        byte[] header = new byte[512];
        String longName = null;
        String longLink = null;
        String paxPath = null;
        String paxLink = null;
        int lastPct = -1;

        while (true) {
            int n = readFully(gz, header, 512);
            if (n < 512) break;
            if (allZero(header)) break;

            String name = str(header, 0, 100);
            String prefix = str(header, 345, 155);
            if (prefix.length() > 0) name = prefix + "/" + name;
            long mode = parse(header, 100, 8);
            long size = parse(header, 124, 12);
            char type = (char) (header[156] & 0xff);
            String link = str(header, 157, 100);

            if (type == 'L') { longName = readEntryString(gz, size); skipPadding(gz, size); continue; }
            if (type == 'K') { longLink = readEntryString(gz, size); skipPadding(gz, size); continue; }
            if (type == 'x') {
                String content = readEntryString(gz, size);
                String v = paxValue(content, "path");
                if (v != null) paxPath = v;
                v = paxValue(content, "linkpath");
                if (v != null) paxLink = v;
                skipPadding(gz, size);
                continue;
            }
            if (type == 'g') { skipFully(gz, size); skipPadding(gz, size); continue; }

            String nm = name;
            if (paxPath != null) nm = paxPath; else if (longName != null) nm = longName;
            String lk = link;
            if (paxLink != null) lk = paxLink; else if (longLink != null) lk = longLink;
            longName = null; longLink = null; paxPath = null; paxLink = null;

            String rel = nm;
            while (rel.startsWith("./")) rel = rel.substring(2);
            while (rel.startsWith("/")) rel = rel.substring(1);
            if (rel.length() == 0 || rel.equals(".")) { skipFully(gz, size); continue; }
            if (rel.contains("..")) throw new IOException("压缩包含非法路径: " + rel);

            File f = new File(dest, rel);
            boolean consumed = false;

            try {
            switch (type) {
                case '0':
                case 0:
                case '7': {
                    File parent = f.getParentFile();
                    if (parent != null) parent.mkdirs();
                    if (f.exists()) f.delete();
                    FileOutputStream out = new FileOutputStream(f);
                    try { copyN(gz, out, size); } finally { out.close(); }
                    consumed = true;
                    chmod(f, (int) mode & 07777);
                    break;
                }
                case '5': {
                    if (f.exists() && !f.isDirectory()) f.delete();
                    f.mkdirs();
                    chmod(f, (int) mode & 07777);
                    break;
                }
                case '2': {
                    File parent = f.getParentFile();
                    if (parent != null) parent.mkdirs();
                    if (f.exists()) f.delete();
                    try {
                        Os.symlink(lk, f.getAbsolutePath());
                    } catch (ErrnoException e) {
                        throw new IOException("创建符号链接失败 " + rel + " -> " + lk, e);
                    }
                    break;
                }
                case '1': {
                    String t = lk;
                    while (t.startsWith("./")) t = t.substring(2);
                    while (t.startsWith("/")) t = t.substring(1);
                    File tf = new File(dest, t);
                    File parent = f.getParentFile();
                    if (parent != null) parent.mkdirs();
                    if (f.exists()) f.delete();
                    try {
                        Os.link(tf.getAbsolutePath(), f.getAbsolutePath());
                    } catch (ErrnoException e) {
                        copyFile(tf, f);
                    }
                    break;
                }
                case '3':
                case '4':
                case '6':
                    break;
                default:
                    skipFully(gz, size);
                    consumed = true;
                    break;
            }
            if (!consumed && size > 0) skipFully(gz, size);
            skipPadding(gz, size);
            } catch (IOException e) {
                throw new IOException("解压失败于 " + rel + "（type=" + type + " size=" + size
                        + "）: " + e.getMessage(), e);
            }

            int pct = (int) (cis.count * 100 / Math.max(1, total));
            if (pct != lastPct) {
                lastPct = pct;
                p.onProgress(pct, rel);
            }
        }
        gz.close();
    }

    private static void chmod(File f, int mode) {
        try {
            Os.chmod(f.getAbsolutePath(), mode == 0 ? 0644 : mode);
        } catch (ErrnoException e) {
            Log.w(TAG, "chmod 失败: " + f.getAbsolutePath());
        }
    }

    private static void copyFile(File from, File to) throws IOException {
        FileInputStream in = new FileInputStream(from);
        FileOutputStream out = new FileOutputStream(to);
        byte[] buf = new byte[1 << 16];
        int n;
        try {
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        } finally {
            in.close();
            out.close();
        }
    }

    private static int readFully(InputStream in, byte[] buf, int len) throws IOException {
        int off = 0;
        while (off < len) {
            int n = in.read(buf, off, len - off);
            if (n < 0) break;
            off += n;
        }
        return off;
    }

    /** 每个条目数据段按 512 字节对齐，读取后必须跳过尾部填充。 */
    private static void skipPadding(InputStream in, long size) throws IOException {
        long pad = (512 - (size % 512)) % 512;
        if (pad > 0) skipFully(in, pad);
    }

    private static void skipFully(InputStream in, long n) throws IOException {
        byte[] buf = new byte[1 << 16];
        while (n > 0) {
            int k = in.read(buf, 0, (int) Math.min(buf.length, n));
            if (k < 0) throw new IOException("压缩包意外结束");
            n -= k;
        }
    }

    private static void copyN(InputStream in, FileOutputStream out, long n) throws IOException {
        byte[] buf = new byte[1 << 16];
        while (n > 0) {
            int k = in.read(buf, 0, (int) Math.min(buf.length, n));
            if (k < 0) throw new IOException("压缩包意外结束");
            out.write(buf, 0, k);
            n -= k;
        }
    }

    private static String readEntryString(InputStream in, long size) throws IOException {
        if (size <= 0 || size > 1 << 20) { skipFully(in, size); return ""; }
        byte[] b = new byte[(int) size];
        if (readFully(in, b, (int) size) < size) throw new IOException("压缩包意外结束");
        int end = b.length;
        while (end > 0 && b[end - 1] == 0) end--;
        return new String(b, 0, end, StandardCharsets.UTF_8);
    }

    private static String paxValue(String content, String key) {
        int i = 0;
        while (i < content.length()) {
            int sp = content.indexOf(' ', i);
            if (sp < 0) break;
            int len;
            try { len = Integer.parseInt(content.substring(i, sp)); }
            catch (NumberFormatException e) { break; }
            if (len <= 0 || i + len > content.length()) break;
            String rec = content.substring(sp + 1, i + len - 1);
            int eq = rec.indexOf('=');
            if (eq > 0 && rec.substring(0, eq).equals(key)) {
                return rec.substring(eq + 1);
            }
            i += len;
        }
        return null;
    }

    private static long parse(byte[] b, int off, int len) {
        if ((b[off] & 0x80) != 0) {
            long v = b[off] & 0x7f;
            for (int i = 1; i < len; i++) v = (v << 8) | (b[off + i] & 0xff);
            return v;
        }
        long v = 0;
        for (int i = 0; i < len; i++) {
            int c = b[off + i] & 0xff;
            if (c == 0 || c == ' ') continue;
            if (c < '0' || c > '7') break;
            v = (v << 3) + (c - '0');
        }
        return v;
    }

    private static String str(byte[] b, int off, int len) {
        int end = off;
        while (end < off + len && b[end] != 0) end++;
        return new String(b, off, end - off, StandardCharsets.UTF_8);
    }

    private static boolean allZero(byte[] b) {
        for (byte x : b) if (x != 0) return false;
        return true;
    }

    static class CountingInputStream extends FilterInputStream {
        long count = 0;

        CountingInputStream(InputStream in) { super(in); }

        @Override public int read() throws IOException {
            int b = super.read();
            if (b >= 0) count++;
            return b;
        }

        @Override public int read(byte[] b, int off, int len) throws IOException {
            int n = super.read(b, off, len);
            if (n > 0) count += n;
            return n;
        }

        @Override public long skip(long n) throws IOException {
            long s = super.skip(n);
            count += s;
            return s;
        }
    }
}
