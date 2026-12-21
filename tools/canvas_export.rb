# Run Canvas's own quiz question exporter (lib/cc/qti/qti_items.rb of instructure/canvas-lms) outside Canvas.
#
# Usage: ruby canvas_export.rb CANVAS_CHECKOUT < questions.json > quiz.xml
#
# Reads a list of questions in the form Canvas stores them. The parts of Rails and of the builder gem that
# the exporter uses are replaced by the small stand-ins below, so nothing has to be installed.
require "bigdecimal"
require "bigdecimal/util"
require "json"

class Object
  def blank? = respond_to?(:empty?) ? !!empty? : !self
  def present? = !blank?
  def presence = present? ? self : nil
  def try(name, ...) = public_send(name, ...)
end

class NilClass
  def try(*) = nil
end

class String
  def blank? = strip.empty?
end

class Array
  def pluck(key) = map { |x| x[key] }
end

class Params < Hash # string and symbol keys mean the same, as in Rails
  def self.from(x)
    case x
    when Hash then new.tap { |h| x.each { |k, v| h.store(k.to_s, from(v)) } }
    when Array then x.map { |v| from(v) }
    else x
    end
  end

  def [](key) = super(key.to_s)
  def []=(key, value)
    store(key.to_s, value)
  end
end

class Xml < BasicObject # Builder::XmlMarkup: any method writes an element of that name
  def initialize = @out = ::String.new
  def _out = @out

  def method_missing(tag, *args, **attrs)
    text = args.reject { |a| ::Hash === a }.map(&:to_s).join
    args.grep(::Hash).each { |h| attrs.merge!(h) }
    @out << "<#{tag}" << attrs.map { |k, v| " #{k}=\"#{_escape(v)}\"" }.join << ">" << _escape(text)
    yield self if ::Kernel.block_given?
    @out << "</#{tag}>"
    self
  end

  def respond_to_missing?(*) = true

  def _escape(value) = value.to_s.gsub("&", "&amp;").gsub("<", "&lt;").gsub(">", "&gt;").gsub("\"", "&quot;")

  %i[! == != instance_eval instance_exec].each { |m| undef_method m }
end

module CC; end
require File.join(ARGV.fetch(0), "lib/cc/qti/qti_items.rb")

class Exporter
  include CC::Qti::QtiItems

  def initialize = @html_exporter = self
  def html_content(html) = html
  def create_key(name) = "g#{name.hash.abs.to_s(16)}"

  # the same few lines as in QtiGenerator, which needs a whole Canvas course
  def meta_field(node, label, entry)
    node.qtimetadatafield do |n|
      n.fieldlabel label
      n.fieldentry entry
    end
  end
end

exporter = Exporter.new
doc = Xml.new
doc.questestinterop("xmlns" => "http://www.imsglobal.org/xsd/ims_qtiasiv1p2") do |qti|
  qti.assessment(ident: "quiz", title: "From Canvas") do |assessment|
    assessment.section(ident: "root_section") do |section|
      Params.from(JSON.parse($stdin.read)).each { |question| exporter.add_quiz_question(section, question) }
    end
  end
end
puts doc._out
